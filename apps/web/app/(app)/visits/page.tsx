"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Paperclip, Search, Trash2 } from "lucide-react";

import { VisitForm } from "@/components/forms/visit-form";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui";
import { Pager } from "@/components/data-cell";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { VISIT_STATUS_LABELS } from "@/lib/constants";
import { formatDateTime } from "@/lib/format";
import { useContacts, useCustomers, useUserMap, useVisits } from "@/lib/hooks";
import type { Visit } from "@/lib/types";

const PAGE_SIZE = 20;

export default function VisitsPage() {
  const { user } = useAuth();
  const [customerId, setCustomerId] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const visits = useVisits({
    customer_id: customerId || undefined,
    status: status || undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const customers = useCustomers();
  const contacts = useContacts();
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  // Any filter change invalidates the current page offset.
  useEffect(() => {
    setOffset(0);
  }, [customerId, status]);

  const remove = useMutation({
    mutationFn: (visit: Visit) =>
      apiFetch<void>(`/visits/${visit.id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["visits"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "删除失败，请稍后重试");
    },
  });

  const customerMap = new Map(
    (customers.data ?? []).map((customer) => [customer.id, customer.name]),
  );
  const contactMap = new Map(
    (contacts.data ?? []).map((contact) => [contact.id, contact.name]),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="拜访"
        description="拜访纪要是客户时间线与后续 AI 分析的证据来源。"
        actions={
          <Button onClick={() => setFormOpen(true)}>
            <CalendarPlus className="h-4 w-4" />
            记录拜访
          </Button>
        }
      />

      {error ? <Alert>{error}</Alert> : null}
      {visits.error ? <Alert>{visits.error.message}</Alert> : null}

      <div className="flex flex-col gap-3 sm:flex-row">
        <Select
          value={customerId}
          onChange={(event) => setCustomerId(event.target.value)}
          className="sm:w-64"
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
          className="sm:w-40"
        >
          <option value="">全部状态</option>
          <option value="planned">计划中</option>
          <option value="completed">已完成</option>
          <option value="cancelled">已取消</option>
        </Select>
      </div>

      {visits.isLoading ? (
        <Card className="space-y-3 p-5">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </Card>
      ) : (visits.data ?? []).length === 0 ? (
        <EmptyState
          title="没有匹配的拜访"
          description="调整筛选条件，或记录一次新的客户拜访。"
          action={
            <Button onClick={() => setFormOpen(true)}>
              <CalendarPlus className="h-4 w-4" />
              记录拜访
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {(visits.data ?? []).map((visit) => {
            const owner =
              visit.owner_user_id === user?.id
                ? "我"
                : userMap.get(visit.owner_user_id ?? "") ?? "—";
            return (
              <Card key={visit.id} className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/customers/${visit.customer_id}`}
                        className="text-sm font-medium text-slate-900 hover:text-indigo-600"
                      >
                        {customerMap.get(visit.customer_id) ?? "未知客户"}
                      </Link>
                      <Badge
                        tone={
                          visit.status === "completed"
                            ? "emerald"
                            : visit.status === "cancelled"
                              ? "slate"
                              : "sky"
                        }
                      >
                        {VISIT_STATUS_LABELS[visit.status]}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">
                      {formatDateTime(visit.visit_at)}
                      {visit.primary_contact_id
                        ? ` · ${contactMap.get(visit.primary_contact_id) ?? "联系人"}`
                        : ""}
                      {` · ${owner}`}
                    </p>
                    <p className="mt-2 line-clamp-2 text-xs leading-5 text-slate-600">
                      {visit.raw_notes || "暂无纪要"}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Link
                      href={`/visits/${visit.id}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
                    >
                      <Paperclip className="h-3 w-3" />
                      附件
                    </Link>
                    <Link
                      href={`/customers/${visit.customer_id}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
                    >
                      <Search className="h-3 w-3" />
                      查看客户
                    </Link>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-rose-600 hover:bg-rose-50"
                      loading={remove.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            "确定删除这次拜访吗？删除后列表不再显示，但审计记录会保留。",
                          )
                        ) {
                          remove.mutate(visit);
                        }
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      删除
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Pager
        total={visits.total ?? 0}
        limit={PAGE_SIZE}
        offset={offset}
        onChange={setOffset}
        label="条拜访"
      />

      <VisitForm open={formOpen} onClose={() => setFormOpen(false)} />
    </div>
  );
}
