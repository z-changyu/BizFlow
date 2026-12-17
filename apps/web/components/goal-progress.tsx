"use client";

import { useState } from "react";
import { Settings2, Target } from "lucide-react";

import { Alert, Button, Card, Skeleton } from "@/components/ui";
import { Missing, NUM_CLASS, PartialMark, YoyPill } from "@/components/data-cell";
import { GoalTargetDialog } from "@/components/goal-target-dialog";
import { useAuth } from "@/lib/auth";
import { formatMoney, formatPercent } from "@/lib/format";
import { useGoals } from "@/lib/hooks";
import type { GoalDashboard, GoalMetric } from "@/lib/types";

const STATE_STYLES: Record<GoalMetric["status"], string> = {
  good: "bg-emerald-50 text-emerald-700",
  slow: "bg-rose-50 text-rose-700",
  neutral: "bg-slate-100 text-slate-500",
};

const FILL_STYLES: Record<GoalMetric["status"], string> = {
  good: "bg-emerald-500",
  slow: "bg-rose-500",
  neutral: "bg-slate-300",
};

function clamp(value: number): number {
  return Math.min(100, Math.max(0, value));
}

function tickEdge(percent: number): "start" | "middle" | "end" {
  if (percent <= 35) return "start";
  if (percent >= 65) return "end";
  return "middle";
}

function GoalCard({
  metric,
  currency,
  periodLabel,
}: {
  metric: GoalMetric;
  currency: string;
  periodLabel: string;
}) {
  const isMoney = metric.unit === "元";
  const current = isMoney
    ? formatMoney(metric.current_value, currency)
    : metric.current_value === null
      ? null
      : Number(metric.current_value).toLocaleString("zh-CN");
  const target = isMoney
    ? formatMoney(metric.target_value, currency)
    : metric.target_value === null
      ? null
      : Number(metric.target_value).toLocaleString("zh-CN");
  const prior = isMoney
    ? formatMoney(metric.prior_value, currency)
    : metric.prior_value === null
      ? null
      : Number(metric.prior_value).toLocaleString("zh-CN");
  const fill = clamp(metric.achievement_rate ?? 0);
  const edge = tickEdge(metric.time_progress);
  const yoyTip =
    metric.yoy_rate === null
      ? "无同期基数"
      : `本期 ${current ?? "—"} ÷ 上一周期 ${prior ?? "—"} − 1（${periodLabel}）`;

  return (
    <Card
      className="flex flex-col p-5"
      data-testid={`goal-card-${metric.metric_key}`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-slate-500">{metric.label}</p>
        <span
          className={`shrink-0 rounded-md px-2 py-0.5 text-[11px] font-medium ${STATE_STYLES[metric.status]}`}
        >
          {metric.status_text}
        </span>
      </div>

      <p className={`mt-2 text-2xl font-semibold text-slate-900 ${NUM_CLASS}`}>
        {current === null ? <Missing /> : current}
        {current === null ? null : (
          <span className="ml-1 text-xs font-normal text-slate-500">
            {metric.unit}
          </span>
        )}
        {metric.incomplete ? <PartialMark /> : null}
      </p>

      <div className="mt-4">
        <div className="flex items-baseline justify-between text-xs text-slate-500">
          <span>目标达成率</span>
          <strong className={`text-sm font-semibold text-slate-800 ${NUM_CLASS}`}>
            {formatPercent(metric.achievement_rate)}
          </strong>
        </div>
        <div
          className="relative mt-2 h-2 rounded-full bg-slate-100"
          role="progressbar"
          aria-label={`${metric.label}目标达成率`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(fill)}
          aria-valuetext={formatPercent(metric.achievement_rate)}
        >
          <div
            className={`h-full rounded-full ${FILL_STYLES[metric.status]}`}
            style={{ width: `${fill}%` }}
          />
          <i
            aria-hidden="true"
            className="absolute -top-1 h-4 w-px bg-slate-500"
            style={{ left: `${clamp(metric.time_progress)}%` }}
          />
          <span
            className={`absolute top-4 whitespace-nowrap text-[10px] text-slate-400 ${NUM_CLASS} ${
              edge === "start"
                ? "translate-x-1"
                : edge === "end"
                  ? "-translate-x-full -ml-1"
                  : "-translate-x-1/2"
            }`}
            style={{ left: `${clamp(metric.time_progress)}%` }}
          >
            时间进度 {formatPercent(metric.time_progress)}
          </span>
        </div>
      </div>

      <dl className="mt-7 grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1.5 border-t border-slate-100 pt-3 text-xs">
        <dt className="text-slate-500">目标值</dt>
        <dd className={`text-right text-slate-700 ${NUM_CLASS}`}>
          {target === null ? (
            <span className="text-slate-400">暂无可比目标</span>
          ) : (
            `${target} ${metric.unit}`
          )}
        </dd>
        <dt className="text-slate-500">上一周期</dt>
        <dd className={`text-right text-slate-700 ${NUM_CLASS}`}>
          {prior === null ? <Missing /> : `${prior} ${metric.unit}`}
        </dd>
        <dt className="text-slate-500">同比</dt>
        <dd className="flex justify-end">
          <YoyPill rate={metric.yoy_rate} tip={yoyTip} />
        </dd>
      </dl>

      <p className="mt-3 text-[11px] leading-5 text-slate-400">
        口径：{metric.formula}；来源：{metric.source}
        {metric.unknown_count > 0
          ? `；${metric.unknown_count} 条金额未填写，合计与比例仅含已填写金额`
          : ""}
      </p>
    </Card>
  );
}

export function GoalsSection({
  teamId,
  ownerId,
}: {
  teamId?: string;
  ownerId?: string;
}) {
  const query = useGoals({ team_id: teamId, owner_id: ownerId });
  const { user } = useAuth();
  const [dialogOpen, setDialogOpen] = useState(false);
  const canWriteTargets =
    user?.role_code === "sales_manager" || user?.role_code === "admin";

  if (query.isLoading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <Skeleton key={index} className="h-56 w-full" />
        ))}
      </div>
    );
  }
  if (query.error || !query.data) {
    return <Alert>目标与时间进度加载失败，请稍后刷新。</Alert>;
  }

  const data: GoalDashboard = query.data;
  const periodLabel = `${data.period.start_date} ~ ${data.period.end_date}`;
  const scopeLabel = data.scope.owner_name
    ? `${data.scope.team_name ?? "未分组"} / ${data.scope.owner_name}`
    : (data.scope.team_name ?? "全部数据范围");

  return (
    <section data-testid="goals" className="space-y-3">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold tracking-tight text-slate-900">
            <Target className="h-4 w-4 text-indigo-600" />
            目标与时间进度
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            统计期间 {periodLabel}（{data.period.days} 天，已过{" "}
            {data.period.elapsed_days} 天）；范围 {scopeLabel}；同比对比{" "}
            {data.period.prior_start_date} ~ {data.period.prior_end_date}。
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canWriteTargets ? (
            <Button
              size="sm"
              variant="secondary"
              data-testid="goal-target-open"
              onClick={() => setDialogOpen(true)}
            >
              <Settings2 className="h-3.5 w-3.5" />
              设置目标
            </Button>
          ) : null}
          <span className="text-[11px] text-slate-400">
            口径 {data.definition_version}
          </span>
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {data.metrics.map((metric) => (
          <GoalCard
            key={metric.metric_key}
            metric={metric}
            currency={data.currency}
            periodLabel={periodLabel}
          />
        ))}
      </div>
      <p className="text-[11px] text-slate-400">
        达成率不低于时间进度记为「进展良好」；没有配置目标或目标为 0 时显示「暂无可比目标」，不做达成率推断。
        未填写金额不补零：当前值只汇总已填写金额，并标注「（不完整）」。
      </p>
      {canWriteTargets ? (
        <GoalTargetDialog
          open={dialogOpen}
          onClose={() => setDialogOpen(false)}
          periodStart={data.period.start_date}
          periodEnd={data.period.end_date}
          scope={{
            scopeType: ownerId ? "owner" : teamId ? "team" : "global",
            teamId,
            ownerId,
          }}
        />
      ) : null}
    </section>
  );
}
