"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";

import { TaskForm } from "@/components/forms/task-form";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Skeleton,
} from "@/components/ui";
import { Pager } from "@/components/data-cell";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  TASK_PRIORITY_LABELS,
  TASK_STATUS_LABELS,
  isOverdue,
} from "@/lib/constants";
import { formatDateTime } from "@/lib/format";
import {
  useCustomerMap,
  useOpportunities,
  useOpportunityMap,
  useTasks,
  useUserMap,
  useUsers,
} from "@/lib/hooks";
import type { Task, TaskStatus } from "@/lib/types";

const PRIORITY_TONES = {
  high: "rose",
  normal: "amber",
  low: "slate",
} as const;

const STATUS_TONES = {
  open: "sky",
  done: "emerald",
  cancelled: "slate",
} as const;

type Tab = "open" | "done" | "all";

const PAGE_SIZE = 20;

export default function TasksPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>("open");
  const [offset, setOffset] = useState(0);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Task | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Filtering and paging both happen server-side; the tab counts come from the
  // total header of a one-row probe so we never fetch the whole list.
  const tasks = useTasks({
    status: tab === "all" ? undefined : tab,
    limit: PAGE_SIZE,
    offset,
  });
  const openCount = useTasks({ status: "open", limit: 1 }).total ?? 0;
  const doneCount = useTasks({ status: "done", limit: 1 }).total ?? 0;
  const allCount = useTasks({ limit: 1 }).total ?? 0;
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);
  const users = useUsers(canSeeUsers);
  const opportunities = useOpportunities();
  const opportunityMap = useOpportunityMap().map;
  const customerMap = useCustomerMap().map;

  // Any tab change invalidates the current page offset.
  useEffect(() => {
    setOffset(0);
  }, [tab]);

  const updateStatus = useMutation({
    mutationFn: ({ task, status }: { task: Task; status: TaskStatus }) =>
      apiFetch<Task>(`/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "更新失败，请稍后重试");
    },
  });

  const cancelTask = useMutation({
    mutationFn: (task: Task) =>
      apiFetch<void>(`/tasks/${task.id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "取消失败，请稍后重试");
    },
  });

  const visibleTasks = tasks.data ?? [];
  const counts = {
    open: openCount,
    done: doneCount,
    all: allCount,
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="跟进任务"
        description="销售看自己的任务，负责人看团队任务；逾期任务会高亮。"
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            新建任务
          </Button>
        }
      />

      {error ? <Alert>{error}</Alert> : null}
      {tasks.error ? <Alert>{tasks.error.message}</Alert> : null}

      <div className="flex flex-wrap gap-2">
        {(
          [
            ["open", "待办", counts.open],
            ["done", "已完成", counts.done],
            ["all", "全部", counts.all],
          ] as const
        ).map(([value, label, count]) => (
          <button
            key={value}
            type="button"
            onClick={() => setTab(value)}
            className={
              tab === value
                ? "rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white"
                : "rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            }
          >
            {label}
            <span className="ml-1 opacity-70">{count}</span>
          </button>
        ))}
      </div>

      {tasks.isLoading ? (
        <Card className="space-y-3 p-5">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </Card>
      ) : visibleTasks.length === 0 ? (
        <EmptyState
          title={tab === "open" ? "没有待办任务" : "没有匹配的任务"}
          description="创建任务后，负责人会在自己的工作台看到它。"
          action={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              新建任务
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {visibleTasks.map((task) => {
            const opportunity = opportunityMap.get(task.opportunity_id ?? "");
            const customer = opportunity
              ? customerMap.get(opportunity.customer_id)
              : undefined;
            const late = task.status === "open" && isOverdue(task.due_at);
            const assignee =
              task.assignee_id === user?.id
                ? "我"
                : userMap.get(task.assignee_id ?? "") ?? "—";

            return (
              <Card key={task.id} className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-medium text-slate-900">
                        {task.title}
                      </p>
                      <Badge tone={STATUS_TONES[task.status]}>
                        {TASK_STATUS_LABELS[task.status]}
                      </Badge>
                      <Badge tone={PRIORITY_TONES[task.priority]}>
                        {TASK_PRIORITY_LABELS[task.priority]}
                      </Badge>
                      {late ? <Badge tone="rose">已逾期</Badge> : null}
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">
                      负责人 {assignee}
                      {task.due_at
                        ? ` · 截止 ${formatDateTime(task.due_at)}`
                        : " · 未设置截止时间"}
                    </p>
                    {customer || opportunity ? (
                      <p className="mt-1 text-[11px] text-slate-400">
                        {customer?.name ?? "未知客户"}
                        {opportunity ? ` · ${opportunity.name}` : ""}
                      </p>
                    ) : null}
                  </div>

                  <div className="flex shrink-0 gap-2">
                    {task.status === "open" ? (
                      <Button
                        size="sm"
                        onClick={() =>
                          updateStatus.mutate({ task, status: "done" })
                        }
                        loading={updateStatus.isPending}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        完成
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          updateStatus.mutate({ task, status: "open" })
                        }
                        loading={updateStatus.isPending}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        重新打开
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setEditing(task)}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      编辑
                    </Button>
                    {task.status !== "cancelled" ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          if (window.confirm(`确认取消「${task.title}」？`)) {
                            cancelTask.mutate(task);
                          }
                        }}
                        loading={cancelTask.isPending}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        取消
                      </Button>
                    ) : null}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Pager
        total={tasks.total ?? 0}
        limit={PAGE_SIZE}
        offset={offset}
        onChange={setOffset}
        label="条任务"
      />

      <TaskForm
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        users={canSeeUsers ? users.data : undefined}
        opportunities={opportunities.data}
      />
      <TaskForm
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        task={editing}
      />
    </div>
  );
}
