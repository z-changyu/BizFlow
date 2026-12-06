"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  CircleSlash,
  Clock3,
  FileSearch,
  ShieldAlert,
  Sparkles,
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
  Textarea,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  AGENT_RUN_STATUS_LABELS,
  AMOUNT_MODE_LABELS,
  CLOSE_PRECISION_LABELS,
  REVIEW_STATUS_LABELS,
  STAGES,
  STAGE_LABELS,
} from "@/lib/constants";
import { localInputToIso, toLocalInput } from "@/lib/datetime";
import { formatDateTime } from "@/lib/format";
import { useAgentRun, useAgentRunEvents, useOpportunity, useUsers } from "@/lib/hooks";
import type {
  AmountMode,
  ClosePrecision,
  DiffField,
  ReviewDecision,
  ReviewResult,
  StageCode,
  TaskPriority,
} from "@/lib/types";

const WRITABLE_GROUPS = new Set(["stage", "amount", "expected_close"]);

const FIELD_LABELS: Record<string, string> = {
  "customer.customer_name": "客户名称",
  "contact.contact_name": "联系人",
  "stage.stage_code": "商机阶段",
  "amount.amount_group": "金额组",
  "expected_close.expected_close_group": "预计签约时间",
  "basic.name": "商机名称",
};

interface TaskDraft {
  title: string;
  due_at: string;
  priority: TaskPriority;
  assignee_id: string;
}

function fieldLabel(field: DiffField): string {
  return (
    FIELD_LABELS[`${field.field_group}.${field.field}`] ??
    `${field.field_group}.${field.field}`
  );
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") {
    return STAGE_LABELS[value] ?? value;
  }
  if (typeof value !== "object") return String(value);
  const data = value as Record<string, unknown>;
  if ("mode" in data) {
    const mode = data.mode as AmountMode;
    if (mode === "unknown") return "待确认";
    const currency = (data.currency as string) ?? "";
    if (mode === "single") {
      const estimate = data.is_estimate ? "（估算）" : "";
      return `${currency} ${data.value ?? "—"}${estimate}`;
    }
    return `${currency} ${data.min_value ?? "—"} – ${data.max_value ?? "—"}`;
  }
  if ("precision" in data) {
    const precision = data.precision as ClosePrecision;
    if (precision === "unknown") return "待确认";
    const label = CLOSE_PRECISION_LABELS[precision] ?? precision;
    return `${data.start ?? "—"} ~ ${data.end ?? "—"}（${label}）`;
  }
  return JSON.stringify(value);
}

function confidenceTone(confidence: number): "emerald" | "amber" | "rose" {
  if (confidence >= 0.85) return "emerald";
  if (confidence >= 0.7) return "amber";
  return "rose";
}

function locatorLabel(field: DiffField): string {
  const evidence = field.evidence;
  if (!evidence) return "无证据";
  const source = evidence.attachment_id
    ? `附件 ${evidence.attachment_id.slice(0, 8)}`
    : "无附件";
  if (evidence.locator_type === "page") {
    return `${source} · 第 ${evidence.locator.page_no ?? "?"} 页`;
  }
  if (evidence.locator_type === "paragraph") {
    return `${source} · 段落 ${Number(evidence.locator.paragraph_index ?? 0) + 1}`;
  }
  if (evidence.locator_type === "table_cell") {
    return `${source} · 表格 ${evidence.locator.table_index ?? 0} / ${evidence.locator.row_index ?? 0} / ${evidence.locator.column_index ?? 0}`;
  }
  return `${source} · ${evidence.locator_type ?? "证据"}`;
}

export default function AgentRunReviewPage() {
  const params = useParams<{ id: string }>();
  const runId = params.id;
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const canAssign =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const usersQuery = useUsers(canAssign);
  const runQuery = useAgentRun(runId);
  const run = runQuery.data;
  useAgentRunEvents(
    runId,
    run?.status === "queued" || run?.status === "running",
  );
  const diff = run?.diff ?? null;
  const opportunityQuery = useOpportunity(diff?.target_opportunity_id);
  const opportunity = opportunityQuery.data;

  const [stageCode, setStageCode] = useState<StageCode>("initial_contact");
  const [amountMode, setAmountMode] = useState<AmountMode>("unknown");
  const [amountValue, setAmountValue] = useState("");
  const [amountMin, setAmountMin] = useState("");
  const [amountMax, setAmountMax] = useState("");
  const [currency, setCurrency] = useState("CNY");
  const [isEstimate, setIsEstimate] = useState(true);
  const [inputUnit, setInputUnit] = useState("");
  const [amountSourceText, setAmountSourceText] = useState("");
  const [closePrecision, setClosePrecision] =
    useState<ClosePrecision>("unknown");
  const [closeStart, setCloseStart] = useState("");
  const [closeEnd, setCloseEnd] = useState("");
  const [closeSourceText, setCloseSourceText] = useState("");
  const [anchorDate, setAnchorDate] = useState("");
  const [tasks, setTasks] = useState<TaskDraft[]>([]);
  const [selectedGroups, setSelectedGroups] = useState<
    Record<string, boolean>
  >({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const keyRef = useRef<{ payload: string; key: string } | null>(null);

  useEffect(() => {
    if (!diff) return;
    const stage = diff.fields.find(
      (item) => item.field_group === "stage",
    )?.new_value;
    setStageCode(
      (typeof stage === "string"
        ? stage
        : opportunity?.stage_code ?? "initial_contact") as StageCode,
    );

    const amount = diff.fields.find(
      (item) => item.field_group === "amount",
    )?.new_value as Record<string, unknown> | null | undefined;
    const amountData = (amount ?? opportunity) as
      | Record<string, unknown>
      | null
      | undefined;
    if (amountData && "mode" in amountData) {
      const mode = (amountData.mode as AmountMode) ?? "unknown";
      setAmountMode(mode);
      setAmountValue(String(amountData.value ?? ""));
      setAmountMin(String(amountData.min_value ?? ""));
      setAmountMax(String(amountData.max_value ?? ""));
      setCurrency(String(amountData.currency ?? "CNY"));
      setIsEstimate(Boolean(amountData.is_estimate ?? true));
      setInputUnit(String(amountData.input_unit ?? ""));
      setAmountSourceText(String(amountData.source_text ?? ""));
    } else {
      setAmountMode("unknown");
      setAmountValue("");
      setAmountMin("");
      setAmountMax("");
      setCurrency("CNY");
      setIsEstimate(true);
      setInputUnit("");
      setAmountSourceText("");
    }

    const close = diff.fields.find(
      (item) => item.field_group === "expected_close",
    )?.new_value as Record<string, unknown> | null | undefined;
    const closeData = (close ?? opportunity) as
      | Record<string, unknown>
      | null
      | undefined;
    if (closeData && "precision" in closeData) {
      setClosePrecision(
        (closeData.precision as ClosePrecision) ?? "unknown",
      );
      setCloseStart(String(closeData.start ?? ""));
      setCloseEnd(String(closeData.end ?? ""));
      setCloseSourceText(String(closeData.source_text ?? ""));
      setAnchorDate(String(closeData.anchor_date ?? ""));
    } else {
      setClosePrecision("unknown");
      setCloseStart("");
      setCloseEnd("");
      setCloseSourceText("");
      setAnchorDate("");
    }

    setTasks(
      diff.tasks.map((task) => ({
        title: task.title,
        due_at: toLocalInput(task.due_at),
        priority: task.priority,
        assignee_id: user?.id ?? "",
      })),
    );

    const selected: Record<string, boolean> = {};
    for (const field of diff.fields) {
      if (WRITABLE_GROUPS.has(field.field_group)) {
        selected[field.field_group] =
          field.validation_errors.length === 0 && field.new_value !== null;
      }
    }
    setSelectedGroups(selected);
  }, [diff, opportunity, user?.id]);

  const mutation = useMutation({
    mutationFn: async (payload: Record<string, unknown>) => {
      const text = JSON.stringify(payload);
      if (!keyRef.current || keyRef.current.payload !== text) {
        keyRef.current = { payload: text, key: crypto.randomUUID() };
      }
      return apiFetch<ReviewResult>(`/agent-runs/${runId}/review`, {
        method: "POST",
        headers: { "Idempotency-Key": keyRef.current.key },
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (result) => {
      keyRef.current = null;
      setError(null);
      setSuccess(
        result.replayed
          ? "该请求此前已提交，已返回原结果。"
          : `已提交：${REVIEW_STATUS_LABELS[result.review_status]}。`,
      );
      void queryClient.invalidateQueries({ queryKey: ["agent-runs"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setSuccess(null);
      if (err instanceof ApiError && err.status === 409) {
        setError(`${err.message}。请刷新后重试，或使用新的 Idempotency-Key。`);
        return;
      }
      setError(err instanceof ApiError ? err.message : "提交失败，请稍后重试");
    },
  });

  function buildAmountGroup() {
    if (amountMode === "unknown") return { mode: "unknown" };
    if (amountMode === "single") {
      return {
        mode: "single",
        value: amountValue,
        currency,
        is_estimate: isEstimate,
        input_unit: inputUnit || null,
        source_text: amountSourceText || null,
      };
    }
    return {
      mode: "range",
      min: amountMin,
      max: amountMax,
      currency,
      is_estimate: isEstimate,
      input_unit: inputUnit || null,
      source_text: amountSourceText || null,
    };
  }

  function buildCloseGroup() {
    if (closePrecision === "unknown") {
      return { precision: "unknown", source_text: closeSourceText || null };
    }
    return {
      start: closeStart,
      end: closeEnd,
      precision: closePrecision,
      source_text: closeSourceText || null,
      anchor_date: anchorDate || null,
    };
  }

  function buildSelectedChanges() {
    const changes: Record<string, unknown> = {};
    if (selectedGroups.stage) {
      changes.stage_code = stageCode;
    }
    if (selectedGroups.amount) {
      changes.amount_group = buildAmountGroup();
    }
    if (selectedGroups.expected_close) {
      changes.expected_close_group = buildCloseGroup();
    }
    return changes;
  }

  function submit(decision: ReviewDecision) {
    setError(null);
    setSuccess(null);
    const base = opportunity
      ? { base_opportunity_version: opportunity.version }
      : {};
    if (decision === "approve") {
      mutation.mutate({ decision: "approve", ...base, comment: comment || null });
      return;
    }
    if (decision === "approve_with_edits") {
      mutation.mutate({
        decision: "approve_with_edits",
        ...base,
        changes: buildSelectedChanges(),
        tasks: tasks
          .filter((task) => task.title.trim())
          .map((task) => ({
            title: task.title.trim(),
            due_at: localInputToIso(task.due_at),
            priority: task.priority,
            assignee_id: task.assignee_id || null,
          })),
        comment: comment || null,
      });
      return;
    }
    mutation.mutate({ decision, comment: comment || null });
  }

  if (runQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (!run) {
    return (
      <div className="space-y-4">
        <Alert>{runQuery.error?.message ?? "AgentRun 不存在或不在当前数据范围内。"}</Alert>
        <Link
          href="/visits"
          className="inline-flex items-center gap-2 text-sm font-medium text-indigo-600"
        >
          <ArrowLeft className="h-4 w-4" />
          返回拜访列表
        </Link>
      </div>
    );
  }

  const pending = run.review_status === "pending";
  const blockingFields = (diff?.fields ?? []).filter(
    (item) => item.validation_errors.length > 0,
  );
  const writableFields = (diff?.fields ?? []).filter((item) =>
    WRITABLE_GROUPS.has(item.field_group),
  );
  const selectedCount = writableFields.filter(
    (item) => selectedGroups[item.field_group],
  ).length;
  const allWritableSelected = writableFields.every(
    (item) => selectedGroups[item.field_group],
  );
  const waitingOpportunity = Boolean(
    diff?.target_opportunity_id && opportunityQuery.isLoading,
  );
  const canApprove =
    pending &&
    blockingFields.length === 0 &&
    !waitingOpportunity &&
    allWritableSelected;
  const canSubmitEdits =
    pending &&
    !waitingOpportunity &&
    (selectedCount > 0 || tasks.some((task) => task.title.trim()));

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI 建议审阅"
        description={`运行于 ${formatDateTime(run.created_at)} · ${
          run.model ?? run.provider ?? "未知模型"
        }`}
        actions={
          <Link
            href={`/visits/${run.visit_id}`}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
            返回拜访
          </Link>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <Badge
          tone={
            run.status === "completed"
              ? "emerald"
              : run.status === "failed"
                ? "rose"
                : "sky"
          }
        >
          {AGENT_RUN_STATUS_LABELS[run.status]}
        </Badge>
        <Badge
          tone={
            run.review_status === "pending"
              ? "amber"
              : run.review_status === "rejected"
                ? "rose"
                : "indigo"
          }
        >
          {REVIEW_STATUS_LABELS[run.review_status]}
        </Badge>
        {run.prompt_version ? (
          <span className="text-xs text-slate-400">
            prompt {run.prompt_version} · schema {run.schema_version} · workflow{" "}
            {run.workflow_version}
          </span>
        ) : null}
      </div>

      {run.usage ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-500">
          <span>
            Token：输入 {run.usage.prompt_tokens.toLocaleString()} / 输出{" "}
            {run.usage.completion_tokens.toLocaleString()} / 合计{" "}
            {run.usage.total_tokens.toLocaleString()}
          </span>
          <span>调用 {run.usage.calls} 次</span>
          {run.usage.cached_tokens ? (
            <span>缓存命中 {run.usage.cached_tokens.toLocaleString()}</span>
          ) : null}
          <span className="font-medium text-slate-700">
            {run.cost
              ? `预估费用 ${run.cost_currency ?? ""} ${Number(run.cost).toFixed(4)}`
              : "费用未配置（填写 LLM_*_PRICE_PER_MILLION 后按新 Run 计算）"}
          </span>
        </div>
      ) : null}

      {run.status === "failed" ? (
        <Alert>
          {(run.output?.error as { message?: string } | undefined)?.message ??
            "Agent 执行失败，请重新发起分析。"}
        </Alert>
      ) : null}

      {run.status === "queued" || run.status === "running" ? (
        <Card>
          <CardContent className="flex items-center gap-3 py-8">
            <Sparkles className="h-5 w-5 animate-pulse text-indigo-600" />
            <div>
              <p className="text-sm font-medium text-slate-800">
                AI 正在分析拜访纪要与附件…
              </p>
              <p className="mt-1 text-xs text-slate-500">
                页面会自动刷新，通常需要几秒到一分钟。
              </p>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {success ? (
        <div data-testid="review-success">
          <Alert tone="success">{success}</Alert>
        </div>
      ) : null}
      {error ? <Alert>{error}</Alert> : null}
      {opportunityQuery.error ? (
        <Alert>{opportunityQuery.error.message}</Alert>
      ) : null}

      {run.status === "completed" && diff ? (
        <>
          <Card>
            <CardHeader>
              <div>
                <CardTitle>提取摘要</CardTitle>
                <p className="mt-1 text-xs text-slate-500">
                  置信度由应用层启发式计算，不是模型自报概率。
                </p>
              </div>
              {diff.target_opportunity_id ? (
                <Badge tone="indigo">匹配到既有商机</Badge>
              ) : (
                <Badge tone="amber">确认后将新建商机</Badge>
              )}
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-sm leading-7 text-slate-700">
                {diff.summary || "模型未返回摘要。"}
              </p>
              {diff.warnings.length ? (
                <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  {diff.warnings.map((warning, index) => (
                    <li key={index}>· {warning}</li>
                  ))}
                </ul>
              ) : null}
              {diff.customer_candidates.length > 1 ? (
                <Alert>
                  客户名称匹配到 {diff.customer_candidates.length} 个候选，请人工确认客户。
                </Alert>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>字段级 Diff</CardTitle>
                <p className="mt-1 text-xs text-slate-500">
                  原值、建议值、证据原文与校验提示。
                </p>
              </div>
              <Badge tone={blockingFields.length ? "rose" : "emerald"}>
                {blockingFields.length
                  ? `${blockingFields.length} 个字段需修正`
                  : "全部字段可确认"}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-3">
              {diff.fields.length === 0 ? (
                <EmptyState
                  title="没有可确认的字段"
                  description="模型只提取到了任务或摘要。"
                />
              ) : (
                diff.fields.map((field) => (
                  <div
                    key={`${field.field_group}.${field.field}`}
                    className="rounded-xl border border-slate-200 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <p className="text-sm font-medium text-slate-900">
                          {fieldLabel(field)}
                        </p>
                        <Badge tone={confidenceTone(field.confidence)}>
                          置信度 {Math.round(field.confidence * 100)}%
                        </Badge>
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        {WRITABLE_GROUPS.has(field.field_group) ? (
                          <label className="flex items-center gap-1.5 text-xs text-slate-600">
                            <input
                              type="checkbox"
                              data-testid={`review-field-${field.field_group}`}
                              checked={
                                selectedGroups[field.field_group] ?? false
                              }
                              onChange={(event) =>
                                setSelectedGroups((items) => ({
                                  ...items,
                                  [field.field_group]: event.target.checked,
                                }))
                              }
                              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                            />
                            采纳此字段
                          </label>
                        ) : (
                          <span className="text-[11px] text-slate-400">
                            仅参考，不写入商机
                          </span>
                        )}
                        <span className="text-[11px] text-slate-400">
                          {locatorLabel(field)}
                        </span>
                      </div>
                    </div>
                    <div className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
                      <div className="rounded-lg bg-slate-50 px-3 py-2">
                        <p className="text-[10px] text-slate-400">原值</p>
                        <p className="mt-0.5 text-slate-700">
                          {formatValue(field.old_value)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-indigo-50 px-3 py-2">
                        <p className="text-[10px] text-indigo-400">建议值</p>
                        <p className="mt-0.5 font-medium text-indigo-800">
                          {formatValue(field.new_value)}
                        </p>
                      </div>
                    </div>
                    {field.source_text ? (
                      <p className="mt-2 rounded-lg border border-slate-100 bg-white px-3 py-2 text-xs leading-6 text-slate-500">
                        原文：{field.source_text}
                      </p>
                    ) : null}
                    {field.validation_errors.length ? (
                      <ul className="mt-2 space-y-1 text-xs text-rose-600">
                        {field.validation_errors.map((item, index) => (
                          <li key={index}>· {item}</li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {pending ? (
            <>
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>修改后确认</CardTitle>
                    <p className="mt-1 text-xs text-slate-500">
                      金额组和签约时间组按整组提交；留空或缺失会被后端拒绝。
                    </p>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="商机阶段">
                      <Select
                        value={stageCode}
                        onChange={(event) =>
                          setStageCode(event.target.value as StageCode)
                        }
                      >
                        {STAGES.map((stage) => (
                          <option key={stage.code} value={stage.code}>
                            {stage.label}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="目标商机">
                      <Input
                        disabled
                        value={
                          opportunity?.name ??
                          (diff.target_opportunity_id
                            ? diff.target_opportunity_id
                            : "确认后新建商机")
                        }
                      />
                    </Field>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-slate-700">金额组</p>
                      <Select
                        className="h-8 w-28 text-xs"
                        value={amountMode}
                        onChange={(event) =>
                          setAmountMode(event.target.value as AmountMode)
                        }
                      >
                        {Object.entries(AMOUNT_MODE_LABELS).map(
                          ([value, label]) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ),
                        )}
                      </Select>
                    </div>
                    {amountMode !== "unknown" ? (
                      <div className="mt-3 grid gap-3 sm:grid-cols-3">
                        {amountMode === "single" ? (
                          <Field label="金额">
                            <Input
                              inputMode="decimal"
                              value={amountValue}
                              onChange={(event) =>
                                setAmountValue(event.target.value)
                              }
                              placeholder="800000"
                            />
                          </Field>
                        ) : (
                          <>
                            <Field label="最小金额">
                              <Input
                                inputMode="decimal"
                                value={amountMin}
                                onChange={(event) =>
                                  setAmountMin(event.target.value)
                                }
                              />
                            </Field>
                            <Field label="最大金额">
                              <Input
                                inputMode="decimal"
                                value={amountMax}
                                onChange={(event) =>
                                  setAmountMax(event.target.value)
                                }
                              />
                            </Field>
                          </>
                        )}
                        <Field label="币种">
                          <Input
                            maxLength={3}
                            value={currency}
                            onChange={(event) =>
                              setCurrency(event.target.value.toUpperCase())
                            }
                          />
                        </Field>
                      </div>
                    ) : null}
                    {amountMode !== "unknown" ? (
                      <div className="mt-3 grid gap-3 sm:grid-cols-3">
                        <Field label="输入单位">
                          <Select
                            value={inputUnit}
                            onChange={(event) =>
                              setInputUnit(event.target.value)
                            }
                          >
                            <option value="">未指定</option>
                            <option value="yuan">元</option>
                            <option value="ten_thousand">万元</option>
                            <option value="million">百万元</option>
                          </Select>
                        </Field>
                        <Field label="金额原文" className="sm:col-span-2">
                          <Input
                            value={amountSourceText}
                            onChange={(event) =>
                              setAmountSourceText(event.target.value)
                            }
                            placeholder="例如：约 80 万"
                          />
                        </Field>
                      </div>
                    ) : null}
                    {amountMode !== "unknown" ? (
                      <label className="mt-3 flex items-center gap-2 text-xs text-slate-600">
                        <input
                          type="checkbox"
                          checked={isEstimate}
                          onChange={(event) =>
                            setIsEstimate(event.target.checked)
                          }
                          className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                        />
                        标记为估算值
                      </label>
                    ) : null}
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-slate-700">
                        预计签约时间组
                      </p>
                      <Select
                        className="h-8 w-32 text-xs"
                        value={closePrecision}
                        onChange={(event) =>
                          setClosePrecision(
                            event.target.value as ClosePrecision,
                          )
                        }
                      >
                        {Object.entries(CLOSE_PRECISION_LABELS).map(
                          ([value, label]) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ),
                        )}
                      </Select>
                    </div>
                    {closePrecision !== "unknown" ? (
                      <div className="mt-3 grid gap-3 sm:grid-cols-3">
                        <Field label="开始日期">
                          <Input
                            type="date"
                            value={closeStart}
                            onChange={(event) =>
                              setCloseStart(event.target.value)
                            }
                          />
                        </Field>
                        <Field label="结束日期">
                          <Input
                            type="date"
                            value={closeEnd}
                            onChange={(event) =>
                              setCloseEnd(event.target.value)
                            }
                          />
                        </Field>
                        <Field label="锚点日期">
                          <Input
                            type="date"
                            value={anchorDate}
                            onChange={(event) =>
                              setAnchorDate(event.target.value)
                            }
                          />
                        </Field>
                      </div>
                    ) : null}
                    <div className="mt-3">
                      <Field label="时间原文">
                        <Input
                          value={closeSourceText}
                          onChange={(event) =>
                            setCloseSourceText(event.target.value)
                          }
                          placeholder="例如：明年上半年"
                        />
                      </Field>
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-slate-700">
                        跟进任务
                      </p>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          setTasks((items) => [
                            ...items,
                            {
                              title: "",
                              due_at: "",
                              priority: "normal",
                              assignee_id: user?.id ?? "",
                            },
                          ])
                        }
                      >
                        添加任务
                      </Button>
                    </div>
                    {tasks.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-400">
                        暂无任务；直接确认会使用 Agent 建议的任务。
                      </p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {tasks.map((task, index) => (
                          <li
                            key={index}
                            className="rounded-lg border border-slate-200 p-3"
                          >
                            <div className="grid gap-2 sm:grid-cols-12">
                              <Input
                                className="sm:col-span-6"
                                value={task.title}
                                placeholder="任务标题"
                                onChange={(event) =>
                                  setTasks((items) =>
                                    items.map((item, itemIndex) =>
                                      itemIndex === index
                                        ? { ...item, title: event.target.value }
                                        : item,
                                    ),
                                  )
                                }
                              />
                              <Input
                                className="sm:col-span-3"
                                type="datetime-local"
                                value={task.due_at}
                                onChange={(event) =>
                                  setTasks((items) =>
                                    items.map((item, itemIndex) =>
                                      itemIndex === index
                                        ? {
                                            ...item,
                                            due_at: event.target.value,
                                          }
                                        : item,
                                    ),
                                  )
                                }
                              />
                              <Select
                                className="sm:col-span-2"
                                value={task.priority}
                                onChange={(event) =>
                                  setTasks((items) =>
                                    items.map((item, itemIndex) =>
                                      itemIndex === index
                                        ? {
                                            ...item,
                                            priority: event.target
                                              .value as TaskPriority,
                                          }
                                        : item,
                                    ),
                                  )
                                }
                              >
                                <option value="low">低</option>
                                <option value="normal">普通</option>
                                <option value="high">高</option>
                              </Select>
                              <Button
                                className="sm:col-span-1"
                                size="sm"
                                variant="ghost"
                                onClick={() =>
                                  setTasks((items) =>
                                    items.filter(
                                      (_, itemIndex) => itemIndex !== index,
                                    ),
                                  )
                                }
                              >
                                删除
                              </Button>
                            </div>
                            <div className="mt-2 flex items-center gap-2">
                              <span className="text-[11px] text-slate-500">
                                负责人
                              </span>
                              {canAssign ? (
                                <Select
                                  aria-label="任务负责人"
                                  data-testid="task-assignee"
                                  className="h-8 max-w-xs text-xs"
                                  value={task.assignee_id}
                                  onChange={(event) =>
                                    setTasks((items) =>
                                      items.map((item, itemIndex) =>
                                        itemIndex === index
                                          ? {
                                              ...item,
                                              assignee_id: event.target.value,
                                            }
                                          : item,
                                      ),
                                    )
                                  }
                                >
                                  <option value={user?.id ?? ""}>我自己</option>
                                  {(usersQuery.data ?? [])
                                    .filter((item) => item.id !== user?.id)
                                    .map((item) => (
                                      <option key={item.id} value={item.id}>
                                        {item.name}
                                      </option>
                                    ))}
                                </Select>
                              ) : (
                                <span className="text-xs text-slate-600">
                                  我自己
                                </span>
                              )}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <Field label="审阅备注（可选）">
                    <Textarea
                      value={comment}
                      onChange={(event) => setComment(event.target.value)}
                      placeholder="记录拒绝原因或修改说明"
                    />
                  </Field>
                </CardContent>
              </Card>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-slate-500">
                  已选择 {selectedCount}/{writableFields.length} 个可写字段；未勾选字段不会写入商机。
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    onClick={() => submit("defer")}
                    loading={mutation.isPending}
                  >
                    <Clock3 className="h-4 w-4" />
                    暂缓
                  </Button>
                  <Button
                    variant="danger"
                    onClick={() => submit("reject")}
                    loading={mutation.isPending}
                  >
                    <CircleSlash className="h-4 w-4" />
                    拒绝
                  </Button>
                  <Button
                    variant="secondary"
                    data-testid="review-approve-edits"
                    onClick={() => submit("approve_with_edits")}
                    loading={mutation.isPending}
                    disabled={!canSubmitEdits}
                  >
                    <ShieldAlert className="h-4 w-4" />
                    修改后确认
                  </Button>
                  <Button
                    onClick={() => submit("approve")}
                    loading={mutation.isPending}
                    disabled={!canApprove}
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    采纳建议
                  </Button>
                </div>
              </div>
              {!canApprove && blockingFields.length ? (
                <p className="text-right text-xs text-rose-600">
                  存在未通过校验的字段，请勾选需要修正的字段并使用「修改后确认」。
                </p>
              ) : null}
              {!canApprove &&
              !blockingFields.length &&
              writableFields.length > 0 ? (
                <p className="text-right text-xs text-slate-500">
                  直接采纳需要勾选全部可写字段；否则请使用「修改后确认」。
                </p>
              ) : null}
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center gap-3 py-6">
                <FileSearch className="h-5 w-5 text-slate-400" />
                <div>
                  <p className="text-sm font-medium text-slate-800">
                    该建议已处理：{REVIEW_STATUS_LABELS[run.review_status]}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    如需重新分析，请回到拜访详情发起新的 AgentRun。
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      ) : null}
    </div>
  );
}
