"use client";

import { useDeferredValue, useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";

import { OpportunityForm } from "@/components/forms/opportunity-form";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
  cn,
} from "@/components/ui";
import { Pager } from "@/components/data-cell";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  OPPORTUNITY_STATUS_LABELS,
  STAGES,
} from "@/lib/constants";
import { formatAmount, formatClose } from "@/lib/format";
import { useCustomers, useOpportunities, useUserMap } from "@/lib/hooks";
import type {
  Opportunity,
  OpportunityUpdateResult,
  StageCode,
} from "@/lib/types";

const STATUS_TONES = {
  open: "sky",
  won: "emerald",
  lost: "rose",
  on_hold: "slate",
} as const;

const PAGE_SIZE = 50;

export default function OpportunitiesPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Opportunity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const deferredSearch = useDeferredValue(search);

  const opportunities = useOpportunities({
    q: deferredSearch || undefined,
    customer_id: customerId || undefined,
    status: status || undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const customers = useCustomers();
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);
  const customerMap = new Map(
    (customers.data ?? []).map((customer) => [customer.id, customer.name]),
  );

  // Any filter change invalidates the current page offset.
  useEffect(() => {
    setOffset(0);
  }, [deferredSearch, customerId, status]);

  const move = useMutation({
    mutationFn: ({
      opportunity,
      stage,
    }: {
      opportunity: Opportunity;
      stage: StageCode;
    }) =>
      apiFetch<OpportunityUpdateResult>(
        `/opportunities/${opportunity.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            base_version: opportunity.version,
            stage_code: stage,
          }),
        },
      ),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (err) => {
      setError(
        err instanceof ApiError
          ? err.message
          : "阶段更新失败，请刷新后重试",
      );
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`/opportunities/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.message : "删除商机失败，请稍后重试",
      );
    },
  });

  function onDrop(event: React.DragEvent, stage: StageCode) {
    event.preventDefault();
    const id = event.dataTransfer.getData("text/plain");
    const opportunity = (opportunities.data ?? []).find(
      (item) => item.id === id,
    );
    if (!opportunity || opportunity.stage_code === stage) return;
    move.mutate({ opportunity, stage });
  }

  const total = opportunities.total ?? opportunities.data?.length ?? 0;
  const pageCount = opportunities.data?.length ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="商机漏斗"
        description={`固定五阶段，当前共 ${total} 条商机。拖拽卡片可推进阶段。`}
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            新建商机
          </Button>
        }
      />

      {error ? <Alert>{error}</Alert> : null}
      {opportunities.error ? <Alert>{opportunities.error.message}</Alert> : null}

      <div className="flex flex-col gap-3 lg:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索商机名称"
            className="pl-9"
          />
        </div>
        <Select
          value={customerId}
          onChange={(event) => setCustomerId(event.target.value)}
          className="lg:w-64"
        >
          <option value="">全部客户</option>
          {(customers.data ?? []).map((customer) => (
            <option key={customer.id} value={customer.id}>
              {customer.name}
            </option>
          ))}
        </Select>
        <Select
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="lg:w-40"
        >
          <option value="">全部状态</option>
          <option value="open">推进中</option>
          <option value="won">赢单</option>
          <option value="lost">输单</option>
          <option value="on_hold">暂停</option>
        </Select>
      </div>

      {opportunities.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
          {STAGES.map((stage) => (
            <Skeleton key={stage.code} className="h-64 w-full" />
          ))}
        </div>
      ) : pageCount === 0 ? (
        <EmptyState
          title="还没有商机"
          description="创建第一个商机，或调整筛选条件。"
          action={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              新建商机
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
          {STAGES.map((stage) => {
            const items = (opportunities.data ?? []).filter(
              (item) => item.stage_code === stage.code,
            );
            return (
              <section
                key={stage.code}
                className={cn("rounded-2xl border p-3", stage.headerClass)}
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => onDrop(event, stage.code)}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span
                      className={cn("h-2 w-2 rounded-full", stage.dotClass)}
                    />
                    <h2 className="text-xs font-semibold text-slate-700">
                      {stage.label}
                    </h2>
                  </div>
                  <span className="rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-medium text-slate-500">
                    {items.length}
                  </span>
                </div>

                <div className="mt-3 space-y-2">
                  {items.map((opportunity) => (
                    <article
                      key={opportunity.id}
                      draggable
                      role="button"
                      tabIndex={0}
                      onDragStart={(event) =>
                        event.dataTransfer.setData(
                          "text/plain",
                          opportunity.id,
                        )
                      }
                      onClick={() => setEditing(opportunity)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") setEditing(opportunity);
                      }}
                      className="cursor-pointer rounded-xl border border-slate-200 bg-white p-3 shadow-sm transition hover:border-indigo-200 hover:shadow"
                    >
                      <p className="text-xs font-semibold text-slate-900">
                        {opportunity.name}
                      </p>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        {customerMap.get(opportunity.customer_id) ?? "未知客户"}
                      </p>
                      <p className="mt-2 text-xs font-medium text-slate-700">
                        {formatAmount(opportunity)}
                      </p>
                      <p className="mt-1 text-[10px] text-slate-400">
                        {formatClose(opportunity)}
                      </p>
                      <div className="mt-2 flex items-center justify-between gap-2">
                        <span className="truncate text-[10px] text-slate-400">
                          {userMap.get(opportunity.owner_user_id ?? "") ?? "—"}
                        </span>
                        <div className="flex items-center gap-2">
                          <Badge tone={STATUS_TONES[opportunity.status]}>
                            {OPPORTUNITY_STATUS_LABELS[opportunity.status]}
                          </Badge>
                          <button
                            type="button"
                            className="text-slate-300 transition hover:text-rose-600"
                            title="删除商机"
                            onClick={(event) => {
                              event.stopPropagation();
                              if (
                                window.confirm(
                                  `确认删除商机「${opportunity.name}」？`,
                                )
                              ) {
                                remove.mutate(opportunity.id);
                              }
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                  {items.length === 0 ? (
                    <p className="rounded-lg border border-dashed border-slate-200 bg-white/50 px-2 py-6 text-center text-[10px] text-slate-400">
                      拖拽商机到这里
                    </p>
                  ) : null}
                </div>
              </section>
            );
          })}
        </div>
      )}

      <Pager
        total={total}
        limit={PAGE_SIZE}
        offset={offset}
        onChange={setOffset}
        label="条商机"
      />
      <p className="text-[11px] text-slate-400">
        分页展示：每页 {PAGE_SIZE} 条，阶段列上的数量是当前页内的数量；拖拽推进阶段后仍留在本页。
      </p>

      <OpportunityForm
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        customers={customers.data}
      />
      <OpportunityForm
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        opportunity={editing}
        customers={customers.data}
      />
    </div>
  );
}
