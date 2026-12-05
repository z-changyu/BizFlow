"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Alert, Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { TASK_PRIORITY_LABELS, TASK_STATUS_LABELS } from "@/lib/constants";
import { localInputToIso, toLocalInput } from "@/lib/datetime";
import type {
  Opportunity,
  Task,
  TaskPriority,
  TaskStatus,
  UserSummary,
} from "@/lib/types";

export function TaskForm({
  open,
  onClose,
  task,
  users,
  opportunities,
}: {
  open: boolean;
  onClose: () => void;
  task?: Task | null;
  users?: UserSummary[];
  opportunities?: Opportunity[];
}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("normal");
  const [status, setStatus] = useState<TaskStatus>("open");
  const [opportunityId, setOpportunityId] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setTitle(task?.title ?? "");
    setAssigneeId(task?.assignee_id ?? user?.id ?? "");
    setDueAt(toLocalInput(task?.due_at ?? null));
    setPriority(task?.priority ?? "normal");
    setStatus(task?.status ?? "open");
    setOpportunityId(task?.opportunity_id ?? "");
    setError(null);
  }, [open, task, user?.id]);

  const mutation = useMutation({
    mutationFn: async () => {
      const iso = dueAt ? localInputToIso(dueAt) : null;
      if (task) {
        return apiFetch<Task>(`/tasks/${task.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            title: title.trim(),
            due_at: iso,
            status,
            priority,
          }),
        });
      }
      const payload: Record<string, unknown> = {
        title: title.trim(),
        due_at: iso,
        priority,
        opportunity_id: opportunityId || null,
      };
      if (users) {
        payload.assignee_id = assigneeId || null;
      }
      return apiFetch<Task>("/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      onClose();
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "保存失败，请稍后重试");
    },
  });

  function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    mutation.mutate();
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={task ? "编辑任务" : "新建任务"}
      description={
        task
          ? "更新任务状态、截止时间和优先级。"
          : "负责人必须在你的数据范围内；销售默认分配给自己。"
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button type="submit" form="task-form" loading={mutation.isPending}>
            保存
          </Button>
        </>
      }
    >
      <form id="task-form" className="space-y-4" onSubmit={onSubmit}>
        {error ? <Alert>{error}</Alert> : null}
        <Field label="任务标题">
          <Input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="例如：安排产品演示"
            required
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {users && !task ? (
            <Field label="负责人">
              <Select
                value={assigneeId}
                onChange={(event) => setAssigneeId(event.target.value)}
              >
                {users.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
          <Field label="截止时间">
            <Input
              type="datetime-local"
              value={dueAt}
              onChange={(event) => setDueAt(event.target.value)}
            />
          </Field>
          <Field label="优先级">
            <Select
              value={priority}
              onChange={(event) =>
                setPriority(event.target.value as TaskPriority)
              }
            >
              {Object.entries(TASK_PRIORITY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          {task ? (
            <Field label="状态">
              <Select
                value={status}
                onChange={(event) =>
                  setStatus(event.target.value as TaskStatus)
                }
              >
                {Object.entries(TASK_STATUS_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>
          ) : (
            <Field label="关联商机">
              <Select
                value={opportunityId}
                onChange={(event) => setOpportunityId(event.target.value)}
              >
                <option value="">不关联</option>
                {(opportunities ?? []).map((opportunity) => (
                  <option key={opportunity.id} value={opportunity.id}>
                    {opportunity.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </div>
      </form>
    </Modal>
  );
}
