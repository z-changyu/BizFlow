"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import { useOutboxEvents } from "@/lib/hooks";
import type { OutboxEvent, OutboxStatus } from "@/lib/types";

const STATUS_LABELS: Record<OutboxStatus, string> = {
  pending: "待投递",
  delivering: "投递中",
  delivered: "已投递",
  dead: "死信",
};

export default function OutboxPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<OutboxStatus>("dead");
  const events = useOutboxEvents(status, user?.role_code === "admin");

  const retry = useMutation({
    mutationFn: (event: OutboxEvent) =>
      apiFetch<OutboxEvent>(`/outbox/${event.id}/retry`, {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["outbox"] });
    },
  });

  if (user?.role_code !== "admin") {
    return <Alert>只有管理员可以查看投递队列。</Alert>;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="投递队列"
        description="Outbox 事件与 dead-letter 重试。通知失败不会回滚已提交的业务事务。"
        actions={
          <Select
            className="h-9 w-36 text-xs"
            value={status}
            onChange={(event) =>
              setStatus(event.target.value as OutboxStatus)
            }
          >
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        }
      />

      {events.error ? <Alert>{events.error.message}</Alert> : null}
      {retry.error ? (
        <Alert>
          {retry.error instanceof ApiError
            ? retry.error.message
            : "重试失败，请稍后再试"}
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>事件列表</CardTitle>
          <Badge tone={status === "dead" ? "rose" : "slate"}>
            {events.data?.length ?? 0} 条
          </Badge>
        </CardHeader>
        <CardContent>
          {events.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : (events.data ?? []).length === 0 ? (
            <EmptyState
              title="没有事件"
              description={
                status === "dead"
                  ? "当前没有 dead-letter，通知投递正常。"
                  : "当前状态下没有 Outbox 事件。"
              }
            />
          ) : (
            <ul className="space-y-2">
              {(events.data ?? []).map((event) => (
                <li
                  key={event.id}
                  className="rounded-xl border border-slate-200 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          tone={
                            event.status === "dead"
                              ? "rose"
                              : event.status === "delivered"
                                ? "emerald"
                                : "amber"
                          }
                        >
                          {STATUS_LABELS[event.status]}
                        </Badge>
                        <p className="text-sm font-medium text-slate-900">
                          {event.event_type}
                        </p>
                        <span className="text-xs text-slate-400">
                          尝试 {event.attempts} 次
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        {formatDateTime(event.created_at)} ·{" "}
                        {event.aggregate_type}
                        {event.aggregate_id
                          ? ` / ${event.aggregate_id.slice(0, 8)}`
                          : ""}
                      </p>
                      {event.last_error ? (
                        <p className="mt-1 text-xs text-rose-600">
                          {event.last_error}
                        </p>
                      ) : null}
                    </div>
                    {event.status === "dead" ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => retry.mutate(event)}
                        loading={retry.isPending}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        重试
                      </Button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
