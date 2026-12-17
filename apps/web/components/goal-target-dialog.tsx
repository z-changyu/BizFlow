"use client";

import { useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Settings2 } from "lucide-react";

import {
  Alert,
  Badge,
  Button,
  Field,
  Input,
  Modal,
  Select,
  Skeleton,
} from "@/components/ui";
import { NUM_CLASS } from "@/components/data-cell";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useGoalTargetOptions, useGoalTargets } from "@/lib/hooks";
import type { MetricTarget } from "@/lib/types";

const SCOPE_LABELS: Record<string, string> = {
  global: "全局",
  team: "团队",
  owner: "个人",
};

const SCOPE_HINTS: Record<string, string> = {
  global: "全部数据范围的目标；下钻到团队或个人时不会回退使用。",
  team: "仅对该团队生效；下钻到个人时不会回退使用。",
  owner: "仅对该负责人生效；回到团队或全局视图时不会回退使用。",
};

export type TargetScopeDefault = {
  scopeType: "global" | "team" | "owner";
  teamId?: string;
  ownerId?: string;
};

function scopeName(
  target: MetricTarget,
  teams: Map<string, string>,
  owners: Map<string, string>,
): string {
  if (target.scope_type === "team") {
    return `团队 · ${teams.get(target.team_id ?? "") ?? "未知团队"}`;
  }
  if (target.scope_type === "owner") {
    return `个人 · ${owners.get(target.owner_user_id ?? "") ?? "未知负责人"}`;
  }
  return "全局";
}

function parsePositive(value: string): number | null {
  const numeric = Number(value.trim());
  if (!Number.isFinite(numeric) || numeric <= 0) return null;
  return numeric;
}

function TargetHistory({
  targets,
  teams,
  owners,
  metricLabels,
}: {
  targets: MetricTarget[];
  teams: Map<string, string>;
  owners: Map<string, string>;
  metricLabels: Map<string, string>;
}) {
  if (targets.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-200 px-4 py-6 text-center text-xs text-slate-500">
        还没有配置任何目标。保存后这里会列出全部目标及其周期。
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-left text-xs">
        <caption className="sr-only">已配置的目标列表</caption>
        <thead className="text-slate-400">
          <tr>
            <th scope="col" className="pb-2 pr-3 font-medium">
              指标
            </th>
            <th scope="col" className="pb-2 pr-3 font-medium">
              范围
            </th>
            <th scope="col" className="pb-2 pr-3 font-medium">
              周期
            </th>
            <th scope="col" className="pb-2 pr-3 font-medium">
              目标值
            </th>
            <th scope="col" className="pb-2 pr-3 font-medium">
              备注
            </th>
            <th scope="col" className="pb-2 font-medium">
              更新于
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {targets.map((target) => (
            <tr key={target.id}>
              <td className="py-2 pr-3 font-medium text-slate-700">
                {metricLabels.get(target.metric_key) ?? target.metric_key}
              </td>
              <td className="py-2 pr-3">
                <Badge tone={target.scope_type === "global" ? "indigo" : "slate"}>
                  {scopeName(target, teams, owners)}
                </Badge>
              </td>
              <td className={`py-2 pr-3 text-slate-600 ${NUM_CLASS}`}>
                {target.period_start} ~ {target.period_end}
              </td>
              <td className={`py-2 pr-3 font-medium text-slate-800 ${NUM_CLASS}`}>
                {Number(target.target_value).toLocaleString("zh-CN", {
                  maximumFractionDigits: 4,
                })}{" "}
                {target.unit}
              </td>
              <td className="max-w-[200px] py-2 pr-3 text-slate-500">
                {target.notes ?? "—"}
              </td>
              <td className={`py-2 text-slate-400 ${NUM_CLASS}`}>
                {formatDate(target.updated_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function GoalTargetDialog({
  open,
  onClose,
  periodStart,
  periodEnd,
  scope,
}: {
  open: boolean;
  onClose: () => void;
  periodStart: string;
  periodEnd: string;
  scope: TargetScopeDefault;
}) {
  const queryClient = useQueryClient();
  const options = useGoalTargetOptions(open);
  const targets = useGoalTargets();

  const [metricKey, setMetricKey] = useState("");
  const [scopeType, setScopeType] = useState<"global" | "team" | "owner">(
    scope.scopeType,
  );
  const [teamId, setTeamId] = useState(scope.teamId ?? "");
  const [ownerId, setOwnerId] = useState(scope.ownerId ?? "");
  const [periodStartInput, setPeriodStartInput] = useState(periodStart);
  const [periodEndInput, setPeriodEndInput] = useState(periodEnd);
  const [targetValue, setTargetValue] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const metrics = useMemo(() => options.data?.metrics ?? [], [options.data]);
  const effectiveMetricKey = metricKey || metrics[0]?.key || "";
  const currentMetric = metrics.find((item) => item.key === effectiveMetricKey);
  const teamOptions = useMemo(() => options.data?.teams ?? [], [options.data]);
  const ownerOptions = useMemo(() => options.data?.owners ?? [], [options.data]);
  const effectiveTeamId = teamId || teamOptions[0]?.id || "";
  const effectiveOwnerId = ownerId || ownerOptions[0]?.id || "";

  const teamNames = useMemo(
    () => new Map(teamOptions.map((item) => [item.id, item.name])),
    [teamOptions],
  );
  const ownerNames = useMemo(
    () => new Map(ownerOptions.map((item) => [item.id, item.name])),
    [ownerOptions],
  );
  const metricLabels = useMemo(
    () => new Map(metrics.map((item) => [item.key, item.label])),
    [metrics],
  );

  const parsedValue = parsePositive(targetValue);
  const periodValid =
    Boolean(periodStartInput) &&
    Boolean(periodEndInput) &&
    periodEndInput >= periodStartInput;
  const scopeValid =
    scopeType === "global" ||
    (scopeType === "team" && Boolean(effectiveTeamId)) ||
    (scopeType === "owner" && Boolean(effectiveOwnerId));
  const canSubmit = Boolean(effectiveMetricKey) && parsedValue !== null && periodValid && scopeValid;

  const mutation = useMutation({
    mutationFn: () =>
      apiFetch<MetricTarget>("/dashboard/goals/targets", {
        method: "POST",
        body: JSON.stringify({
          metric_key: effectiveMetricKey,
          scope_type: scopeType,
          team_id: scopeType === "team" ? effectiveTeamId : null,
          owner_user_id: scopeType === "owner" ? effectiveOwnerId : null,
          period_start: periodStartInput,
          period_end: periodEndInput,
          target_value: targetValue.trim(),
          notes: notes.trim() || null,
        }),
      }),
    onSuccess: () => {
      setError(null);
      setTargetValue("");
      setNotes("");
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "goals"] });
      void queryClient.invalidateQueries({
        queryKey: ["dashboard", "goal-targets"],
      });
      onClose();
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "保存目标失败");
    },
  });

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="xl"
      title="设置目标"
      description="目标按「指标 + 范围 + 周期」唯一确定；同一组合重复保存会覆盖原值。"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            取消
          </Button>
          <Button
            data-testid="goal-target-save"
            onClick={() => mutation.mutate()}
            loading={mutation.isPending}
            disabled={!canSubmit}
          >
            保存目标
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <Alert>{error}</Alert> : null}

        {options.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : options.error ? (
          <Alert>可选项加载失败，请稍后重试。</Alert>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="指标" hint={currentMetric?.formula}>
              <Select
                data-testid="goal-target-metric"
                value={effectiveMetricKey}
                onChange={(event) => setMetricKey(event.target.value)}
              >
                {metrics.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label}（{item.unit}）
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="范围" hint={SCOPE_HINTS[scopeType]}>
              <Select
                data-testid="goal-target-scope"
                value={scopeType}
                onChange={(event) =>
                  setScopeType(
                    event.target.value as "global" | "team" | "owner",
                  )
                }
              >
                {Object.entries(SCOPE_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>

            {scopeType === "team" ? (
              <Field label="团队" className="sm:col-span-2">
                <Select
                  data-testid="goal-target-team"
                  value={effectiveTeamId}
                  onChange={(event) => setTeamId(event.target.value)}
                >
                  {teamOptions.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </Select>
              </Field>
            ) : null}
            {scopeType === "owner" ? (
              <Field label="负责人" className="sm:col-span-2">
                <Select
                  data-testid="goal-target-owner"
                  value={effectiveOwnerId}
                  onChange={(event) => setOwnerId(event.target.value)}
                >
                  {ownerOptions.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </Select>
              </Field>
            ) : null}

            <Field label="周期开始">
              <Input
                data-testid="goal-target-period-start"
                type="date"
                value={periodStartInput}
                onChange={(event) => setPeriodStartInput(event.target.value)}
              />
            </Field>
            <Field
              label="周期结束"
              hint={periodValid ? undefined : "结束日期不能早于开始日期"}
            >
              <Input
                data-testid="goal-target-period-end"
                type="date"
                value={periodEndInput}
                onChange={(event) => setPeriodEndInput(event.target.value)}
              />
            </Field>

            <Field
              label={`目标值${currentMetric ? `（${currentMetric.unit}）` : ""}`}
              hint={
                parsedValue === null
                  ? "请输入大于 0 的数值；目标为 0 时卡片只会显示「暂无可比目标」"
                  : undefined
              }
            >
              <Input
                data-testid="goal-target-value"
                inputMode="decimal"
                value={targetValue}
                onChange={(event) => setTargetValue(event.target.value)}
                placeholder="例如 120"
              />
            </Field>
            <Field label="备注（可选）">
              <Input
                data-testid="goal-target-notes"
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder="口径说明、拆解依据等"
              />
            </Field>
          </div>
        )}

        <div className="space-y-2 border-t border-slate-100 pt-4">
          <h3 className="flex items-center gap-2 text-xs font-semibold text-slate-700">
            <Settings2 className="h-3.5 w-3.5 text-indigo-600" />
            已配置的目标
          </h3>
          {targets.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            <TargetHistory
              targets={targets.data ?? []}
              teams={teamNames}
              owners={ownerNames}
              metricLabels={metricLabels}
            />
          )}
          <p className="text-[11px] leading-5 text-slate-400">
            范围严格匹配：全局目标不会在团队或个人视图里回退使用，团队目标也不会在个人视图里回退。
            因此下钻后卡片可能显示「暂无可比目标」，这表示该范围确实没有配置目标，而不是数据缺失。
          </p>
        </div>
      </div>
    </Modal>
  );
}
