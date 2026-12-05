"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Alert, Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import {
  AMOUNT_MODE_LABELS,
  CLOSE_PRECISION_LABELS,
  OPPORTUNITY_STATUS_LABELS,
  STAGES,
} from "@/lib/constants";
import { useCustomers } from "@/lib/hooks";
import type {
  AmountMode,
  ClosePrecision,
  Customer,
  Opportunity,
  OpportunityStatus,
  OpportunityUpdateResult,
  StageCode,
} from "@/lib/types";

export function OpportunityForm({
  open,
  onClose,
  opportunity,
  customers,
  defaultCustomerId,
}: {
  open: boolean;
  onClose: () => void;
  opportunity?: Opportunity | null;
  customers?: Customer[];
  defaultCustomerId?: string;
}) {
  const queryClient = useQueryClient();
  const customersQuery = useCustomers();
  const customerOptions = customers ?? customersQuery.data ?? [];

  const [customerId, setCustomerId] = useState("");
  const [name, setName] = useState("");
  const [status, setStatus] = useState<OpportunityStatus>("open");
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
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    if (opportunity) {
      setCustomerId(opportunity.customer_id);
      setName(opportunity.name);
      setStatus(opportunity.status);
      setStageCode(opportunity.stage_code);
      setAmountMode(opportunity.amount_mode);
      setAmountValue(opportunity.amount_value ?? "");
      setAmountMin(opportunity.amount_min_value ?? "");
      setAmountMax(opportunity.amount_max_value ?? "");
      setCurrency(opportunity.amount_currency ?? "CNY");
      setIsEstimate(opportunity.amount_is_estimate ?? true);
      setInputUnit("");
      setAmountSourceText("");
      setClosePrecision(opportunity.expected_close_precision);
      setCloseStart(opportunity.expected_close_start ?? "");
      setCloseEnd(opportunity.expected_close_end ?? "");
      setCloseSourceText("");
      setAnchorDate("");
    } else {
      setCustomerId(defaultCustomerId ?? "");
      setName("");
      setStatus("open");
      setStageCode("initial_contact");
      setAmountMode("unknown");
      setAmountValue("");
      setAmountMin("");
      setAmountMax("");
      setCurrency("CNY");
      setIsEstimate(true);
      setInputUnit("");
      setAmountSourceText("");
      setClosePrecision("unknown");
      setCloseStart("");
      setCloseEnd("");
      setCloseSourceText("");
      setAnchorDate("");
    }
    setError(null);
  }, [open, opportunity?.id, defaultCustomerId]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (!opportunity) {
        if (!customerId || !name.trim()) {
          throw new ApiError(
            422,
            "validation_failed",
            "请选择客户并填写商机名称",
          );
        }
        return apiFetch<Opportunity>("/opportunities", {
          method: "POST",
          body: JSON.stringify({
            customer_id: customerId,
            name: name.trim(),
          }),
        });
      }

      const payload: Record<string, unknown> = {
        base_version: opportunity.version,
        name: name.trim(),
        status,
        stage_code: stageCode,
      };

      if (amountMode === "unknown") {
        payload.amount_group = { mode: "unknown" };
      } else if (amountMode === "single") {
        payload.amount_group = {
          mode: "single",
          value: amountValue,
          currency,
          is_estimate: isEstimate,
          input_unit: inputUnit || null,
          source_text: amountSourceText || null,
        };
      } else {
        payload.amount_group = {
          mode: "range",
          min: amountMin,
          max: amountMax,
          currency,
          is_estimate: isEstimate,
          input_unit: inputUnit || null,
          source_text: amountSourceText || null,
        };
      }

      if (closePrecision === "unknown") {
        payload.expected_close_group = {
          precision: "unknown",
          source_text: closeSourceText || null,
        };
      } else {
        payload.expected_close_group = {
          start: closeStart,
          end: closeEnd,
          precision: closePrecision,
          source_text: closeSourceText || null,
          anchor_date: anchorDate || null,
        };
      }

      return apiFetch<OpportunityUpdateResult>(
        `/opportunities/${opportunity.id}`,
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      onClose();
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) {
        void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
        setError("商机版本已变化，已刷新列表，请关闭后重新打开再提交。");
        return;
      }
      setError(err instanceof ApiError ? err.message : "保存失败，请稍后重试");
    },
  });

  function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    mutation.mutate();
  }

  const fixedCustomer = Boolean(defaultCustomerId && !opportunity);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={opportunity ? "编辑商机" : "新建商机"}
      description={
        opportunity
          ? `当前版本 v${opportunity.version}；金额与签约时间按字段组整组提交。`
          : "新商机从「初步接触」开始，金额与签约时间可在详情中补充。"
      }
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button
            type="submit"
            form="opportunity-form"
            loading={mutation.isPending}
          >
            保存
          </Button>
        </>
      }
    >
      <form id="opportunity-form" className="space-y-4" onSubmit={onSubmit}>
        {error ? <Alert>{error}</Alert> : null}

        {!opportunity ? (
          <>
            <Field label="客户">
              <Select
                value={customerId}
                onChange={(event) => setCustomerId(event.target.value)}
                disabled={fixedCustomer}
                required
              >
                <option value="">请选择客户</option>
                {customerOptions.map((customer) => (
                  <option key={customer.id} value={customer.id}>
                    {customer.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="商机名称">
              <Input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="例如：一期数字化项目"
                required
              />
            </Field>
          </>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="商机名称" className="sm:col-span-3">
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  required
                />
              </Field>
              <Field label="阶段">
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
              <Field label="状态">
                <Select
                  value={status}
                  onChange={(event) =>
                    setStatus(event.target.value as OpportunityStatus)
                  }
                >
                  {Object.entries(OPPORTUNITY_STATUS_LABELS).map(
                    ([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ),
                  )}
                </Select>
              </Field>
              <Field label="客户">
                <Input
                  value={
                    customerOptions.find((item) => item.id === customerId)
                      ?.name ?? customerId
                  }
                  disabled
                />
              </Field>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-semibold text-slate-700">金额组</p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    unknown / single / range 三态互斥，整组提交。
                  </p>
                </div>
                <Select
                  className="h-8 w-28 text-xs"
                  value={amountMode}
                  onChange={(event) =>
                    setAmountMode(event.target.value as AmountMode)
                  }
                >
                  {Object.entries(AMOUNT_MODE_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </div>

              {amountMode !== "unknown" ? (
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  {amountMode === "single" ? (
                    <Field label="金额">
                      <Input
                        inputMode="decimal"
                        value={amountValue}
                        onChange={(event) => setAmountValue(event.target.value)}
                        placeholder="800000"
                      />
                    </Field>
                  ) : (
                    <>
                      <Field label="最小金额">
                        <Input
                          inputMode="decimal"
                          value={amountMin}
                          onChange={(event) => setAmountMin(event.target.value)}
                          placeholder="800000"
                        />
                      </Field>
                      <Field label="最大金额">
                        <Input
                          inputMode="decimal"
                          value={amountMax}
                          onChange={(event) => setAmountMax(event.target.value)}
                          placeholder="1000000"
                        />
                      </Field>
                    </>
                  )}
                  <Field label="币种">
                    <Input
                      value={currency}
                      maxLength={3}
                      onChange={(event) =>
                        setCurrency(event.target.value.toUpperCase())
                      }
                      placeholder="CNY"
                    />
                  </Field>
                </div>
              ) : null}

              {amountMode !== "unknown" ? (
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  <Field label="输入单位">
                    <Select
                      value={inputUnit}
                      onChange={(event) => setInputUnit(event.target.value)}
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
                      placeholder="例如：约 80 万，预算待确认"
                    />
                  </Field>
                </div>
              ) : null}

              {amountMode !== "unknown" ? (
                <label className="mt-3 flex items-center gap-2 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    checked={isEstimate}
                    onChange={(event) => setIsEstimate(event.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  标记为估算值
                </label>
              ) : null}
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-semibold text-slate-700">
                    预计签约时间组
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    区间与精度整体提交；相对时间需要保留锚点。
                  </p>
                </div>
                <Select
                  className="h-8 w-32 text-xs"
                  value={closePrecision}
                  onChange={(event) =>
                    setClosePrecision(event.target.value as ClosePrecision)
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
                      onChange={(event) => setCloseStart(event.target.value)}
                    />
                  </Field>
                  <Field label="结束日期">
                    <Input
                      type="date"
                      value={closeEnd}
                      onChange={(event) => setCloseEnd(event.target.value)}
                    />
                  </Field>
                  <Field label="锚点日期">
                    <Input
                      type="date"
                      value={anchorDate}
                      onChange={(event) => setAnchorDate(event.target.value)}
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
          </>
        )}
      </form>
    </Modal>
  );
}
