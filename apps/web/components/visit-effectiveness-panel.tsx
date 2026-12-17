"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  CircleSlash,
  Download,
  ListPlus,
  Repeat2,
  Target,
  Timer,
  Users,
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
  Input,
  Select,
  Skeleton,
  StatCard,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { STAGE_LABELS } from "@/lib/constants";
import { formatDateTime, formatDays, formatRate } from "@/lib/format";
import { useVisitEffectiveness, useVisitEffectivenessGroups } from "@/lib/hooks";
import { NUM_CLASS, Pager } from "@/components/data-cell";

const PAGE_SIZE = 15;

const ACTION_COLORS = [
  "bg-indigo-500",
  "bg-sky-500",
  "bg-amber-500",
  "bg-rose-500",
  "bg-emerald-500",
];

const PROGRESS_LABELS: Record<string, string> = {
  stage: "阶段推进",
  amount: "金额更新",
  expected_close: "签约时间更新",
};

const ACTION_LABELS: Record<string, string> = {
  routine: "常规跟进",
  focus: "重点跟进",
  push: "攻坚推进",
  escalate: "需上级介入",
  progressed: "已推进",
};

function scopeQuery(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value);
  }
  const text = search.toString();
  return text ? `&${text}` : "";
}

function progressLabel(value: string | null): string {
  if (!value) return "无进展";
  return value
    .split(",")
    .map((item) => PROGRESS_LABELS[item] ?? item)
    .join(" + ");
}

/** An undefined rate is neutral, never "good" or "bad". */
function rateTone(
  rate: number | null,
  threshold: number,
): "emerald" | "amber" | "sky" {
  if (rate === null) return "sky";
  return rate >= threshold ? "emerald" : "amber";
}

export function VisitEffectivenessPanel({
  teamId,
  ownerId,
  onSelectTeam,
  onSelectOwner,
}: {
  teamId?: string;
  ownerId?: string;
  onSelectTeam?: (teamId: string, teamName: string) => void;
  onSelectOwner?: (ownerId: string, ownerName: string) => void;
} = {}) {
  const query = useVisitEffectiveness(90, { team_id: teamId, owner_id: ownerId });
  const queryClient = useQueryClient();
  const [industry, setIndustry] = useState("");
  const [progress, setProgress] = useState("");
  const [action, setAction] = useState("");
  const [keyword, setKeyword] = useState("");
  const [offset, setOffset] = useState(0);
  const [taskMessage, setTaskMessage] = useState<string | null>(null);
  const [taskError, setTaskError] = useState<string | null>(null);
  const scopeParams = scopeQuery({ team_id: teamId, owner_id: ownerId });

  // Drill-down owns the scope: drop filters that would contradict it.
  useEffect(() => {
    setKeyword("");
  }, [teamId, ownerId]);

  const createTasks = useMutation({
    mutationFn: (action?: string) =>
      apiFetch<{ created: number; skipped: number }>(
        `/dashboard/visit-effectiveness/follow-up-tasks?days=90${scopeParams}${
          action ? `&action=${encodeURIComponent(action)}` : ""
        }`,
        { method: "POST" },
      ),
    onSuccess: (result, action) => {
      setTaskError(null);
      const scope = action
        ? `「${ACTION_LABELS[action] ?? action}」类别`
        : "全部无进展组";
      setTaskMessage(
        `${scope}：已创建 ${result.created} 个跟进任务，跳过 ${result.skipped} 个已存在任务。`,
      );
      void queryClient.invalidateQueries({
        queryKey: ["dashboard", "visit-effectiveness"],
      });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (err) => {
      setTaskMessage(null);
      setTaskError(
        err instanceof ApiError ? err.message : "生成跟进任务失败",
      );
    },
  });

  const data = query.data;
  const groupPage = useVisitEffectivenessGroups(90, {
    team_id: teamId,
    owner_id: ownerId,
    industry: industry || undefined,
    action: action || undefined,
    progress: progress || undefined,
    q: keyword.trim() || undefined,
    limit: PAGE_SIZE,
    offset,
  });

  // Any filter change invalidates the current page offset.
  useEffect(() => {
    setOffset(0);
  }, [teamId, ownerId, industry, action, progress, keyword]);

  if (query.isLoading) {
    return (
      <Card className="space-y-3 p-5">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-48 w-full" />
      </Card>
    );
  }

  if (query.error || !data) {
    return (
      <Card className="p-5 text-sm text-slate-500">
        拜访效能数据加载失败，请稍后刷新。
      </Card>
    );
  }

  const summary = data.summary;
  const maxVisits = Math.max(1, ...data.people.map((item) => item.visits));
  const plottable = data.people.filter((item) => item.push_rate !== null);
  const unplottableCount = data.people.length - plottable.length;
  const industries = [
    ...new Set(data.segments.map((item) => item.industry)),
  ];
  const groups = groupPage.data?.items ?? [];
  const groupTotal = groupPage.data?.total ?? 0;
  const actionSummary = groupPage.data?.action_summary ?? data.action_summary;
  const selectedActionCount =
    actionSummary.find((item) => item.action === action)?.group_count ?? 0;
  const actionTotal = Math.max(
    1,
    actionSummary.reduce((sum, item) => sum + item.group_count, 0),
  );
  const funnel = [
    { label: "已完成拜访", value: summary.completed_visits },
    { label: "关联商机", value: summary.linked_visits },
    { label: "产生进展", value: summary.effective_visits },
    { label: "赢单商机", value: summary.won_opportunities },
  ];
  const funnelMax = Math.max(1, ...funnel.map((item) => item.value));

  return (
    <section data-testid="visit-effectiveness" className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-900">
            拜访效能
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            近 {data.days} 天；进展只认已确认的阶段、金额或签约时间变化，窗口{" "}
            {data.progress_window_days} 天。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`/api/dashboard/visit-effectiveness/export?days=90${scopeParams}`}
            className="inline-flex h-9 items-center gap-1 rounded-lg border border-slate-200 px-3 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            导出 CSV
          </a>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => createTasks.mutate(undefined)}
            loading={createTasks.isPending}
            disabled={summary.no_progress_groups === 0}
          >
            <ListPlus className="h-3.5 w-3.5" />
            生成跟进任务
          </Button>
          <span className="text-[11px] text-slate-400">
            口径 {data.definition_version}
          </span>
        </div>
      </div>
      <p className="text-[11px] text-slate-400">
        「生成跟进任务」只为全部无进展组建任务；「已推进」类别不会生成任务。
        需要按行动类别建任务时，先在下方行动清单里选中类别。
      </p>

      {taskMessage ? <Alert>{taskMessage}</Alert> : null}
      {taskError ? <Alert>{taskError}</Alert> : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="有效拜访率"
          value={formatRate(summary.effective_visit_rate)}
          hint={`${summary.effective_visits} / ${summary.completed_visits} 次拜访产生已确认进展`}
          icon={<CheckCircle2 className="h-5 w-5" />}
          tone={rateTone(summary.effective_visit_rate, 0.5)}
        />
        <StatCard
          label="重复拜访推动率"
          value={formatRate(summary.push_rate)}
          hint={`${summary.progressed_groups} / ${summary.repeat_groups} 个重复拜访组有进展`}
          icon={<Repeat2 className="h-5 w-5" />}
          tone={rateTone(summary.push_rate, 0.5)}
        />
        <StatCard
          label="无进展重复拜访"
          value={summary.no_progress_groups}
          hint="≥2 次拜访且无已确认变化"
          icon={<AlertTriangle className="h-5 w-5" />}
          tone={summary.no_progress_groups > 0 ? "amber" : "emerald"}
        />
        <StatCard
          label="拜访商机覆盖率"
          value={formatRate(summary.opportunity_coverage_rate)}
          hint={`${summary.linked_visits} / ${summary.completed_visits} 次拜访已关联商机`}
          icon={<Target className="h-5 w-5" />}
          tone={rateTone(summary.opportunity_coverage_rate, 0.7)}
        />
        <StatCard
          label="客户覆盖率"
          value={formatRate(summary.coverage_rate)}
          hint={`覆盖 ${summary.covered_customers} / 负责 ${summary.assigned_customers} 家客户`}
          icon={<Users className="h-5 w-5" />}
          tone="sky"
        />
        <StatCard
          label="平均跟进间隔"
          value={formatDays(summary.avg_days_between_visits)}
          hint="同一客户相邻两次已完成拜访的平均间隔"
          icon={<Timer className="h-5 w-5" />}
          tone="sky"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>活动 → 进展漏斗</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                拜访只有关联商机并产生已确认变化，才算进入进展层。
              </p>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div
              role="img"
              aria-label={funnel
                .map((item) => `${item.label} ${item.value}`)
                .join("，")}
              className="space-y-3"
            >
              {funnel.map((item, index) => (
                <div key={item.label}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="text-slate-600">{item.label}</span>
                    <span className="font-medium text-slate-900 tabular-nums">
                      {item.value}
                    </span>
                  </div>
                  <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={[
                        "h-full rounded-full",
                        index === 0
                          ? "bg-indigo-500"
                          : index === 1
                            ? "bg-sky-500"
                            : index === 2
                              ? "bg-emerald-500"
                              : "bg-amber-500",
                      ].join(" ")}
                      style={{
                        width: `${Math.max(2, (item.value / funnelMax) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
            <p className="pt-1 text-[11px] text-slate-400">
              赢单商机按关联商机去重统计；无关联商机的拜访不计入进展层。
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>人效矩阵</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                横轴拜访量，纵轴推动率，气泡大小为客户覆盖数；不要只看拜访量。
              </p>
            </div>
          </CardHeader>
          <CardContent>
            {data.people.length === 0 ? (
              <EmptyState
                title="暂无人员数据"
                description="当前周期还没有已完成拜访。"
              />
            ) : (
              <svg
                viewBox="0 0 620 230"
                role="img"
                aria-label="人效矩阵散点图"
                className="h-56 w-full"
              >
                {[0, 0.25, 0.5, 0.75, 1].map((value) => (
                  <g key={value}>
                    <line
                      x1="48"
                      x2="600"
                      y1={190 - value * 160}
                      y2={190 - value * 160}
                      stroke="#e2e8f0"
                      strokeDasharray="3 3"
                    />
                    <text
                      x="4"
                      y={194 - value * 160}
                      fill="#94a3b8"
                      fontSize="10"
                    >
                      {Math.round(value * 100)}%
                    </text>
                  </g>
                ))}
                {plottable.slice(0, 20).map((person) => {
                  const x = 58 + (person.visits / maxVisits) * 520;
                  const y = 190 - (person.push_rate ?? 0) * 160;
                  const radius = 4 + (person.coverage_rate ?? 0) * 9;
                  return (
                    <g key={person.owner_user_id ?? person.owner_name}>
                      <circle
                        cx={x}
                        cy={y}
                        r={radius}
                        fill="#6366f1"
                        fillOpacity="0.72"
                        stroke="#fff"
                        strokeWidth="1.5"
                      >
                        <title>
                          {person.owner_name} · 拜访 {person.visits} 次 · 推动率{" "}
                          {formatRate(person.push_rate, 0)} · 覆盖{" "}
                          {formatRate(person.coverage_rate, 0)}
                        </title>
                      </circle>
                      <text
                        x={x}
                        y={Math.min(222, y + radius + 10)}
                        textAnchor="middle"
                        fill="#64748b"
                        fontSize="9"
                      >
                        {person.owner_name}
                      </text>
                    </g>
                  );
                })}
                <text
                  x="310"
                  y="222"
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="10"
                >
                  拜访量
                </text>
              </svg>
            )}
            {unplottableCount > 0 ? (
              <p className="mt-2 text-[11px] text-slate-400">
                {unplottableCount} 人因没有重复拜访组，推动率无分母，未绘制在图上。
              </p>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>团队维度</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              覆盖率按团队负责的活跃客户计算；推动率只统计重复拜访组。
            </p>
          </div>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <caption className="sr-only">团队维度的拜访效能指标</caption>
            <thead>
              <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                <th scope="col" className="py-2 pr-4 font-medium">
                  团队
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  拜访
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  覆盖客户
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  覆盖率
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  重复拜访组
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  推动率
                </th>
                <th scope="col" className="py-2 font-medium">
                  无进展
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.teams.map((item) => (
                <tr key={item.team_id ?? item.team_name}>
                  <td className="sticky left-0 bg-white py-2.5 pr-4 font-medium text-slate-800 md:static">
                    {onSelectTeam && item.team_id && !ownerId ? (
                      <button
                        type="button"
                        onClick={() => onSelectTeam(item.team_id!, item.team_name)}
                        className="inline-flex items-center gap-1 text-left text-indigo-600 hover:text-indigo-700"
                      >
                        {item.team_name}
                        <span aria-hidden="true">→</span>
                      </button>
                    ) : (
                      item.team_name
                    )}
                  </td>
                  <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                    {item.visits}
                  </td>
                  <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                    {item.covered_customers} / {item.assigned_customers}
                  </td>
                  <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                    {formatRate(item.coverage_rate, 0)}
                  </td>
                  <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                    {item.repeat_groups}
                  </td>
                  <td className="py-2.5 pr-4">
                    {item.push_rate === null ? (
                      <span className="text-xs text-slate-300">—</span>
                    ) : (
                      <Badge tone={item.push_rate >= 0.5 ? "emerald" : "amber"}>
                        {formatRate(item.push_rate, 0)}
                      </Badge>
                    )}
                  </td>
                  <td className="py-2.5 text-slate-600 tabular-nums">
                    {item.no_progress_groups}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.teams.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              当前周期没有团队拜访数据。
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>人员维度</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              点击负责人可下钻到个人明细；下钻后所有指标按该负责人重新计算。
            </p>
          </div>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {data.people.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              当前范围没有人员数据，或当前角色不可见人员明细。
            </p>
          ) : (
            <table className="min-w-full text-sm">
              <caption className="sr-only">人员维度的拜访效能指标</caption>
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                  <th scope="col" className="py-2 pr-4 font-medium">
                    负责人
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    团队
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    拜访
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    覆盖客户
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    覆盖率
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    重复拜访组
                  </th>
                  <th scope="col" className="py-2 pr-4 font-medium">
                    推动率
                  </th>
                  <th scope="col" className="py-2 font-medium">
                    无进展
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.people.map((item) => {
                  const ownerKey = item.owner_user_id;
                  return (
                    <tr key={ownerKey ?? item.owner_name}>
                      <td className="sticky left-0 bg-white py-2.5 pr-4 font-medium text-slate-800 md:static">
                        {onSelectOwner && ownerKey && !ownerId ? (
                          <button
                            type="button"
                            onClick={() => onSelectOwner(ownerKey, item.owner_name)}
                            className="inline-flex items-center gap-1 text-left text-indigo-600 hover:text-indigo-700"
                          >
                            {item.owner_name}
                            <span aria-hidden="true">→</span>
                          </button>
                        ) : (
                          item.owner_name
                        )}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-500">
                        {item.team_name ?? "未分组"}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {item.visits}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {item.covered_customers} / {item.assigned_customers}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {formatRate(item.coverage_rate, 0)}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {item.repeat_groups}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {formatRate(item.push_rate, 0)}
                      </td>
                      <td className="py-2.5 text-slate-600 tabular-nums">
                        {item.no_progress_groups}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>行动清单</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              按无进展天数把重复拜访组分成行动类别；点击类别筛选下方真实明细。
            </p>
          </div>
          {action ? (
            <div className="flex flex-wrap items-center gap-2">
              {action === "progressed" ? (
                <span className="text-[11px] text-slate-400">
                  「已推进」类别不生成跟进任务。
                </span>
              ) : (
                <Button
                  size="sm"
                  variant="secondary"
                  data-testid="action-create-tasks"
                  onClick={() => createTasks.mutate(action)}
                  loading={createTasks.isPending}
                  disabled={selectedActionCount === 0}
                >
                  <ListPlus className="h-3.5 w-3.5" />
                  为「{ACTION_LABELS[action] ?? action}」生成任务
                </Button>
              )}
              <Button size="sm" variant="ghost" onClick={() => setAction("")}>
                清除行动筛选
              </Button>
            </div>
          ) : null}
        </CardHeader>
        <CardContent className="space-y-3">
          <div
            className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
            role="img"
            aria-label={actionSummary
              .map((item) => `${item.label} ${item.group_count} 组`)
              .join("，")}
          >
            {actionSummary.map((item, index) => (
              <div
                key={item.action}
                className={ACTION_COLORS[index % ACTION_COLORS.length]}
                style={{ width: `${(item.group_count / actionTotal) * 100}%` }}
              />
            ))}
          </div>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
            {actionSummary.map((item, index) => (
              <button
                key={item.action}
                type="button"
                aria-pressed={action === item.action}
                onClick={() =>
                  setAction((current) =>
                    current === item.action ? "" : item.action,
                  )
                }
                className={`rounded-xl border p-3 text-left transition ${
                  action === item.action
                    ? "border-indigo-300 bg-indigo-50/60"
                    : "border-slate-200 hover:bg-slate-50"
                }`}
              >
                <span className="flex items-center gap-2 text-xs text-slate-600">
                  <i
                    aria-hidden="true"
                    className={`h-2 w-2 rounded-sm ${ACTION_COLORS[index % ACTION_COLORS.length]}`}
                  />
                  {item.label}
                </span>
                <span
                  className={`mt-1 block text-lg font-semibold text-slate-900 ${NUM_CLASS}`}
                >
                  {item.group_count}
                  <span className="ml-1 text-[11px] font-normal text-slate-500">
                    组
                  </span>
                </span>
                <span className="mt-0.5 block text-[11px] text-slate-400">
                  {item.description}
                  {item.group_count > 0
                    ? ` · ${item.customer_count} 家客户 · 最长 ${item.max_no_progress_days} 天`
                    : ""}
                </span>
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>重复拜访明细</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              同一客户 + 商机 + 负责人 ≥2 次已完成拜访；按无进展优先排序。
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex flex-col gap-2 sm:flex-row">
            <Select
              value={industry}
              onChange={(event) => setIndustry(event.target.value)}
              className="sm:w-40"
            >
              <option value="">全部行业</option>
              {industries.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </Select>
            <Select
              value={progress}
              onChange={(event) => setProgress(event.target.value)}
              className="sm:w-36"
            >
              <option value="">全部进展</option>
              <option value="yes">有进展</option>
              <option value="no">无进展</option>
            </Select>
            <Input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="搜索客户 / 商机 / 负责人"
            />
          </div>
          {groupPage.isLoading ? (
            <Skeleton className="h-40 w-full" />
          ) : groups.length === 0 ? (
            <EmptyState
              title="没有重复拜访组"
              description="当前筛选条件下没有 ≥2 次拜访的客户/商机。"
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <caption className="sr-only">重复拜访组明细</caption>
                <thead>
                  <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                    <th scope="col" className="py-2 pr-4 font-medium">
                      客户 / 商机
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      负责人
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      次数
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      最近拜访
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      当前阶段
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      进展
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      无进展天数
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      行动
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      证据
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {groups.map((item) => (
                    <tr
                      key={`${item.customer_id}-${item.opportunity_id}-${item.owner_user_id}`}
                      className="align-top"
                    >
                      <td className="sticky left-0 bg-white py-2.5 pr-4 md:static">
                        <Link
                          href={`/customers/${item.customer_id}`}
                          className="font-medium text-slate-800 hover:text-indigo-600"
                        >
                          {item.customer_name}
                        </Link>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {item.opportunity_name ?? "未关联商机"}
                        </p>
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600">
                        {item.owner_name}
                        <p className="text-[11px] text-slate-400">
                          {item.team_name ?? "未分组"}
                        </p>
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600 tabular-nums">
                        {item.visit_count}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-500 tabular-nums">
                        {formatDateTime(item.last_visit_at)}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600">
                        {item.current_stage
                          ? STAGE_LABELS[item.current_stage] ??
                            item.current_stage
                          : "—"}
                      </td>
                      <td className="py-2.5 pr-4">
                        {item.progressed ? (
                          <Badge tone="emerald">
                            <CheckCircle2 className="mr-1 h-3 w-3" />
                            {progressLabel(item.progress_type)}
                          </Badge>
                        ) : (
                          <Badge tone="rose">
                            <CircleSlash className="mr-1 h-3 w-3" />
                            无进展
                          </Badge>
                        )}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600 tabular-nums">
                        {item.progressed ? "—" : `${item.no_progress_days} 天`}
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge
                          tone={
                            item.action === "progressed"
                              ? "emerald"
                              : item.action === "escalate"
                                ? "rose"
                                : item.action === "push"
                                  ? "amber"
                                  : "slate"
                          }
                        >
                          {item.action_label}
                        </Badge>
                      </td>
                      <td className="max-w-[240px] py-2.5 text-xs text-slate-500">
                        {item.progress_evidence ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager
            total={groupTotal}
            limit={PAGE_SIZE}
            offset={offset}
            onChange={setOffset}
            label="组"
          />
          <p className="mt-1 text-[11px] text-slate-400">
            无进展组会按最近拜访时间继续累计天数；行动类别由无进展天数推导。
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>数据质量</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              这些缺口会直接影响覆盖率与推动率，建议先补齐再解读指标。
            </p>
          </div>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {[
            [
              "拜访未关联商机",
              data.data_quality.visits_missing_opportunity,
              "影响商机覆盖率与进展归因",
            ],
            [
              "拜访缺目的",
              data.data_quality.visits_missing_purpose,
              "影响目的分布与辅导分析",
            ],
            [
              "拜访缺方式",
              data.data_quality.visits_missing_method,
              "影响方式分布与效率分析",
            ],
            [
              "商机缺金额",
              data.data_quality.opportunities_missing_amount,
              "影响金额与优先级判断",
            ],
            [
              "商机缺签约时间",
              data.data_quality.opportunities_missing_close,
              "影响预测与跟进节奏",
            ],
            [
              "长期未跟进商机",
              data.data_quality.stale_opportunities,
              `长期无拜访的未关闭商机`,
            ],
          ].map(([label, value, hint]) => (
            <div
              key={String(label)}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-3"
            >
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-medium text-slate-700">{label}</p>
                <span className="text-lg font-semibold text-slate-900">
                  {value}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">{hint}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2 text-[11px] text-slate-400">
        <Link href="/visits" className="inline-flex items-center gap-1 hover:text-indigo-600">
          查看拜访明细
          <ArrowUpRight className="h-3 w-3" />
        </Link>
        <Link
          href="/opportunities"
          className="inline-flex items-center gap-1 hover:text-indigo-600"
        >
          查看商机
          <ArrowUpRight className="h-3 w-3" />
        </Link>
      </div>
    </section>
  );
}
