"use client";

import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";

import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PageHeader,
  Skeleton,
} from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useNotifications } from "@/lib/hooks";
import type { Notification } from "@/lib/types";

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const items = notifications.data ?? [];
  const unread = items.filter((item) => !item.read_at).length;

  const markRead = useMutation({
    mutationFn: (id: string) =>
      apiFetch<Notification>(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const markAll = useMutation({
    mutationFn: () =>
      apiFetch<{ count: number }>("/notifications/read-all", {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="通知"
        description="AI 建议审阅结果与后续提醒。"
        actions={
          <Button
            variant="secondary"
            onClick={() => markAll.mutate()}
            loading={markAll.isPending}
            disabled={unread === 0}
          >
            <CheckCheck className="h-4 w-4" />
            全部标为已读
          </Button>
        }
      />

      <Card>
        <CardHeader>
          <CardTitle>最近通知</CardTitle>
          <Badge tone={unread ? "amber" : "slate"}>{unread} 条未读</Badge>
        </CardHeader>
        <CardContent>
          {notifications.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : items.length === 0 ? (
            <EmptyState
              title="还没有通知"
              description="AI 建议被确认、拒绝或暂缓后，会在这里生成通知。"
            />
          ) : (
            <ul className="space-y-2">
              {items.map((item) => (
                <li
                  key={item.id}
                  className="rounded-xl border border-slate-200 p-4 transition hover:bg-slate-50"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                        <Bell className="h-4 w-4" />
                      </span>
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-sm font-medium text-slate-900">
                            {item.title}
                          </p>
                          {!item.read_at ? (
                            <Badge tone="amber">未读</Badge>
                          ) : null}
                        </div>
                        {item.body ? (
                          <p className="mt-1 text-xs leading-6 text-slate-600">
                            {item.body}
                          </p>
                        ) : null}
                        <p className="mt-1 text-[11px] text-slate-400">
                          {formatDateTime(item.created_at)}
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      {item.link ? (
                        <Link
                          href={item.link}
                          onClick={() => {
                            if (!item.read_at) markRead.mutate(item.id);
                          }}
                          className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                        >
                          查看
                        </Link>
                      ) : null}
                      {!item.read_at ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => markRead.mutate(item.id)}
                          loading={markRead.isPending}
                        >
                          已读
                        </Button>
                      ) : null}
                    </div>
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
