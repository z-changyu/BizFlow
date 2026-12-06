"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Save, ShieldCheck } from "lucide-react";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Field,
  Input,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import { useAuditLogs, useRoles, useTeams, useUsers } from "@/lib/hooks";
import type { Team, UserSummary } from "@/lib/types";

export default function AdminPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = user?.role_code === "admin";
  const users = useUsers(isAdmin);
  const roles = useRoles(isAdmin);
  const teams = useTeams(isAdmin);
  const audit = useAuditLogs(isAdmin);
  const [error, setError] = useState<string | null>(null);
  const [teamName, setTeamName] = useState("");
  const [teamParent, setTeamParent] = useState("");
  const [draft, setDraft] = useState<Record<string, { role: string; team: string }>>(
    {},
  );

  const updateUser = useMutation({
    mutationFn: ({
      id,
      roleCode,
      teamId,
    }: {
      id: string;
      roleCode: string;
      teamId: string;
    }) =>
      apiFetch<UserSummary>(`/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          role_code: roleCode,
          team_id: teamId || null,
        }),
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["users"] });
      void queryClient.invalidateQueries({ queryKey: ["audit-logs"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "保存用户失败");
    },
  });

  const createTeam = useMutation({
    mutationFn: () =>
      apiFetch<Team>("/teams", {
        method: "POST",
        body: JSON.stringify({
          name: teamName.trim(),
          parent_team_id: teamParent || null,
        }),
      }),
    onSuccess: () => {
      setTeamName("");
      setTeamParent("");
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
      void queryClient.invalidateQueries({ queryKey: ["audit-logs"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "创建团队失败");
    },
  });

  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <PageHeader title="管理后台" description="仅管理员可访问。" />
        <Alert>当前账号没有管理权限。</Alert>
      </div>
    );
  }

  if (users.isLoading || roles.isLoading || teams.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  return (
    <div className="space-y-6" data-testid="admin-page">
      <PageHeader
        title="管理后台"
        description="用户角色/团队、团队主数据和最近审计记录。"
      />
      {error ? <Alert>{error}</Alert> : null}

      <Card>
        <CardHeader>
          <div>
            <CardTitle>用户角色与团队</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              修改角色或团队会立即影响该用户的数据范围，并写入审计。
            </p>
          </div>
          <Badge tone="indigo">
            <ShieldCheck className="mr-1 h-3 w-3" />
            管理员
          </Badge>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                <th className="py-2 pr-4 font-medium">用户</th>
                <th className="py-2 pr-4 font-medium">角色</th>
                <th className="py-2 pr-4 font-medium">团队</th>
                <th className="py-2 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(users.data ?? []).map((item) => {
                const current = draft[item.id] ?? {
                  role: item.role_code,
                  team: item.team_id ?? "",
                };
                return (
                  <tr key={item.id}>
                    <td className="py-3 pr-4">
                      <p className="font-medium text-slate-800">{item.name}</p>
                      <p className="text-[11px] text-slate-500">{item.email}</p>
                    </td>
                    <td className="py-3 pr-4">
                      <Select
                        value={current.role}
                        onChange={(event) =>
                          setDraft((prev) => ({
                            ...prev,
                            [item.id]: { ...current, role: event.target.value },
                          }))
                        }
                        className="w-44"
                      >
                        {(roles.data ?? []).map((role) => (
                          <option key={role.role_code} value={role.role_code}>
                            {role.name}
                          </option>
                        ))}
                      </Select>
                    </td>
                    <td className="py-3 pr-4">
                      <Select
                        value={current.team}
                        onChange={(event) =>
                          setDraft((prev) => ({
                            ...prev,
                            [item.id]: { ...current, team: event.target.value },
                          }))
                        }
                        className="w-44"
                      >
                        <option value="">未分配</option>
                        {(teams.data ?? []).map((team) => (
                          <option key={team.id} value={team.id}>
                            {team.name}
                          </option>
                        ))}
                      </Select>
                    </td>
                    <td className="py-3 text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          updateUser.mutate({
                            id: item.id,
                            roleCode: current.role,
                            teamId: current.team,
                          })
                        }
                        loading={updateUser.isPending}
                      >
                        <Save className="h-3.5 w-3.5" />
                        保存
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>团队</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                团队用于数据范围；有成员或下级团队时不能删除。
              </p>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
              <Field label="团队名称">
                <Input
                  value={teamName}
                  onChange={(event) => setTeamName(event.target.value)}
                  placeholder="例如：华南组"
                />
              </Field>
              <Field label="上级团队">
                <Select
                  value={teamParent}
                  onChange={(event) => setTeamParent(event.target.value)}
                >
                  <option value="">无</option>
                  {(teams.data ?? []).map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="flex items-end">
                <Button
                  onClick={() => createTeam.mutate()}
                  loading={createTeam.isPending}
                  disabled={!teamName.trim()}
                >
                  <Plus className="h-4 w-4" />
                  新增
                </Button>
              </div>
            </div>
            <div className="divide-y divide-slate-100">
              {(teams.data ?? []).map((team) => (
                <div
                  key={team.id}
                  className="flex items-center justify-between py-2 text-sm"
                >
                  <div>
                    <p className="font-medium text-slate-800">{team.name}</p>
                    <p className="text-[11px] text-slate-500">
                      {team.member_count} 名成员
                      {team.parent_team_id
                        ? ` · 上级 ${teams.data?.find((item) => item.id === team.parent_team_id)?.name ?? "—"}`
                        : ""}
                    </p>
                  </div>
                  <Badge tone="slate">{team.id.slice(0, 8)}</Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>最近审计</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                最近 100 条管理、审阅、导出与删除动作。
              </p>
            </div>
          </CardHeader>
          <CardContent>
            <div className="max-h-[360px] divide-y divide-slate-100 overflow-auto">
              {(audit.data ?? []).map((item) => (
                <div key={item.id} className="py-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-700">
                      {item.action}
                    </span>
                    <span className="text-slate-400">
                      {formatDateTime(item.created_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-slate-500">
                    {item.actor_name ?? "系统"} · {item.entity_type}
                  </p>
                </div>
              ))}
              {(audit.data ?? []).length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-400">
                  暂无审计记录
                </p>
              ) : null}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
