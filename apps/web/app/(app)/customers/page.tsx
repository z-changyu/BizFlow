"use client";

import { useDeferredValue, useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Trash2, UserPlus } from "lucide-react";

import { CustomerForm } from "@/components/forms/customer-form";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui";
import { Pager } from "@/components/data-cell";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useCustomers, useUserMap } from "@/lib/hooks";

const PAGE_SIZE = 20;

export default function CustomersPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const deferredSearch = useDeferredValue(search);

  const remove = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`/customers/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.message : "删除失败，请稍后重试",
      );
    },
  });

  const customers = useCustomers({
    q: deferredSearch || undefined,
    status: status || undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  // Any filter change invalidates the current page offset.
  useEffect(() => {
    setOffset(0);
  }, [deferredSearch, status]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="客户"
        description="客户主数据、联系人和拜访时间线的入口。"
        actions={
          <Button onClick={() => setFormOpen(true)}>
            <UserPlus className="h-4 w-4" />
            新建客户
          </Button>
        }
      />

      {customers.error ? <Alert>{customers.error.message}</Alert> : null}
      {error ? <Alert>{error}</Alert> : null}

      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索客户名称"
            className="pl-9"
          />
        </div>
        <Select
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="sm:w-40"
        >
          <option value="">全部状态</option>
          <option value="active">活跃</option>
          <option value="inactive">停用</option>
        </Select>
      </div>

      {customers.isLoading ? (
        <Card className="space-y-3 p-5">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </Card>
      ) : (customers.data ?? []).length === 0 ? (
        <EmptyState
          title="没有匹配的客户"
          description="调整搜索条件，或创建第一个客户。"
          action={
            <Button onClick={() => setFormOpen(true)}>
              <UserPlus className="h-4 w-4" />
              新建客户
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs text-slate-500">
                  <th className="px-5 py-3 font-medium">客户</th>
                  <th className="px-5 py-3 font-medium">行业 / 区域</th>
                  <th className="px-5 py-3 font-medium">负责人</th>
                  <th className="px-5 py-3 font-medium">状态</th>
                  <th className="px-5 py-3 font-medium">版本</th>
                  <th className="px-5 py-3 font-medium" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(customers.data ?? []).map((customer) => {
                  const owner =
                    customer.owner_user_id === user?.id
                      ? "我"
                      : userMap.get(customer.owner_user_id ?? "") ?? "—";
                  return (
                    <tr key={customer.id} className="hover:bg-slate-50/60">
                      <td className="px-5 py-3">
                        <Link
                          href={`/customers/${customer.id}`}
                          className="font-medium text-slate-900 hover:text-indigo-600"
                        >
                          {customer.name}
                        </Link>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {[customer.industry, customer.region]
                          .filter(Boolean)
                          .join(" · ") || "—"}
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-600">{owner}</td>
                      <td className="px-5 py-3">
                        <Badge
                          tone={customer.status === "active" ? "emerald" : "slate"}
                        >
                          {customer.status === "active" ? "活跃" : "停用"}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-400">
                        v{customer.version}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <div className="flex items-center justify-end gap-3">
                          <Link
                            href={`/customers/${customer.id}`}
                            className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                          >
                            详情
                          </Link>
                          <button
                            type="button"
                            className="text-slate-400 transition hover:text-rose-600"
                            title="删除客户"
                            onClick={() => {
                              if (
                                window.confirm(
                                  `确认删除「${customer.name}」及其联系人、拜访和商机？`,
                                )
                              ) {
                                remove.mutate(customer.id);
                              }
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Pager
        total={customers.total ?? 0}
        limit={PAGE_SIZE}
        offset={offset}
        onChange={setOffset}
        label="家客户"
      />

      <CustomerForm open={formOpen} onClose={() => setFormOpen(false)} />
    </div>
  );
}
