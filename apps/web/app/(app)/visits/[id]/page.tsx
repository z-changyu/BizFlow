"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CalendarClock,
  ChevronRight,
  Download,
  FileText,
  Image as ImageIcon,
  Paperclip,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";

import { VisitForm } from "@/components/forms/visit-form";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Skeleton,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  AGENT_RUN_STATUS_LABELS,
  REVIEW_STATUS_LABELS,
  VISIT_METHOD_LABELS,
  VISIT_PURPOSE_LABELS,
  VISIT_STATUS_LABELS,
} from "@/lib/constants";
import { formatDateTime } from "@/lib/format";
import {
  useAgentRuns,
  useAttachments,
  useContacts,
  useCustomers,
  useOpportunities,
  useUserMap,
  useVisit,
} from "@/lib/hooks";
import type { AgentRun, Attachment, ParseStatus } from "@/lib/types";

const PARSE_LABELS: Record<ParseStatus, string> = {
  pending: "排队中",
  processing: "解析中",
  succeeded: "已完成",
  partial: "部分完成",
  failed: "失败",
};

const PARSE_TONES = {
  pending: "sky",
  processing: "sky",
  succeeded: "emerald",
  partial: "amber",
  failed: "rose",
} as const;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function VisitDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [editOpen, setEditOpen] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const visitQuery = useVisit(id);
  const customers = useCustomers();
  const visit = visitQuery.data;
  const contacts = useContacts(visit?.customer_id);
  const opportunities = useOpportunities({
    customer_id: visit?.customer_id,
  });
  const attachments = useAttachments(id);
  const agentRuns = useAgentRuns(id);
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  const analyze = useMutation({
    mutationFn: () =>
      apiFetch<AgentRun>(`/visits/${id}/analyze`, { method: "POST" }),
    onSuccess: (run) => {
      setAgentError(null);
      void queryClient.invalidateQueries({ queryKey: ["agent-runs"] });
      router.push(`/agent-runs/${run.id}`);
    },
    onError: (err) => {
      setAgentError(
        err instanceof ApiError ? err.message : "启动 AI 分析失败，请稍后重试",
      );
    },
  });

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return apiFetch<Attachment>(`/visits/${id}/attachments`, {
        method: "POST",
        body: form,
      });
    },
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ["attachments", id] });
    },
    onError: (err) => {
      setUploadError(
        err instanceof ApiError ? err.message : "上传失败，请稍后重试",
      );
    },
  });

  const reparse = useMutation({
    mutationFn: (attachment: Attachment) =>
      apiFetch<Attachment>(`/attachments/${attachment.id}/reparse`, {
        method: "POST",
      }),
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ["attachments", id] });
    },
    onError: (err) => {
      setUploadError(
        err instanceof ApiError ? err.message : "重新解析失败，请稍后重试",
      );
    },
  });

  if (visitQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!visit) {
    return (
      <div className="space-y-4">
        <Alert>{visitQuery.error?.message ?? "拜访不存在或不在当前数据范围内。"}</Alert>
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

  const customer = customers.data?.find(
    (item) => item.id === visit.customer_id,
  );
  const contact = contacts.data?.find(
    (item) => item.id === visit.primary_contact_id,
  );
  const opportunity = opportunities.data?.find(
    (item) => item.id === visit.opportunity_id,
  );
  const owner =
    visit.owner_user_id === user?.id
      ? "我"
      : userMap.get(visit.owner_user_id ?? "") ?? "—";

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <Link
            href="/visits"
            className="mt-1 rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            aria-label="返回拜访列表"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={`/customers/${visit.customer_id}`}
                className="text-2xl font-semibold tracking-tight text-slate-900 hover:text-indigo-600"
              >
                {customer?.name ?? "拜访详情"}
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
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
              <CalendarClock className="h-4 w-4" />
              {formatDateTime(visit.visit_at)}
              {contact ? <span>· {contact.name}</span> : null}
              <span>· 负责人 {owner}</span>
              {visit.purpose ? (
                <span>· {VISIT_PURPOSE_LABELS[visit.purpose]}</span>
              ) : null}
              {visit.method ? (
                <span>· {VISIT_METHOD_LABELS[visit.method]}</span>
              ) : null}
              {opportunity ? (
                <Link
                  href={`/opportunities?customer_id=${opportunity.customer_id}`}
                  className="text-indigo-600 hover:text-indigo-700"
                >
                  · {opportunity.name}
                </Link>
              ) : null}
            </p>
          </div>
        </div>
        <Button variant="secondary" onClick={() => setEditOpen(true)}>
          编辑拜访
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>拜访纪要</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="whitespace-pre-wrap text-sm leading-7 text-slate-700">
            {visit.raw_notes || "暂无纪要"}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>附件与解析</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              支持 PDF、DOCX、PNG/JPG、TXT/MD；OCR 在 parse-worker 中执行。
            </p>
          </div>
          <div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.png,.jpg,.jpeg,.txt,.md"
              className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) upload.mutate(file);
                event.target.value = "";
              }}
            />
            <Button
              onClick={() => fileInputRef.current?.click()}
              loading={upload.isPending}
            >
              <Upload className="h-4 w-4" />
              上传附件
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {uploadError ? <Alert>{uploadError}</Alert> : null}
          {attachments.error ? (
            <Alert>{attachments.error.message}</Alert>
          ) : null}

          {attachments.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : (attachments.data ?? []).length === 0 ? (
            <EmptyState
              title="还没有附件"
              description="上传 PDF、DOCX、图片或文本，解析结果会显示在这里。"
            />
          ) : (
            <ul className="space-y-3">
              {(attachments.data ?? []).map((attachment) => {
                const report = attachment.parse_report;
                const parsing =
                  attachment.parse_status === "pending" ||
                  attachment.parse_status === "processing";
                const isImage = attachment.mime_type.startsWith("image/");
                return (
                  <li
                    key={attachment.id}
                    className="rounded-xl border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="flex items-start gap-3">
                        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                          {isImage ? (
                            <ImageIcon className="h-4 w-4" />
                          ) : (
                            <FileText className="h-4 w-4" />
                          )}
                        </span>
                        <div>
                          <p className="text-sm font-medium text-slate-900">
                            {attachment.filename}
                          </p>
                          <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                            <Paperclip className="h-3 w-3" />
                            {formatBytes(attachment.file_size)}
                            <span>· {attachment.parser_type ?? "等待解析"}</span>
                            <span>· {formatDateTime(attachment.created_at)}</span>
                          </p>
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <Badge tone={PARSE_TONES[attachment.parse_status]}>
                          {PARSE_LABELS[attachment.parse_status]}
                        </Badge>
                        <a
                          href={`/api/attachments/${attachment.id}/download`}
                          className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 px-2 text-xs text-slate-600 transition hover:bg-slate-50"
                          title="下载原文件"
                        >
                          <Download className="h-3.5 w-3.5" />
                          下载
                        </a>
                        {attachment.parse_status === "partial" ||
                        attachment.parse_status === "failed" ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => reparse.mutate(attachment)}
                            loading={reparse.isPending}
                          >
                            <RefreshCw className="h-3.5 w-3.5" />
                            重新解析
                          </Button>
                        ) : null}
                      </div>
                    </div>

                    {parsing ? (
                      <p className="mt-3 text-xs text-slate-500">
                        正在解析，页面会自动刷新…
                      </p>
                    ) : null}

                    {report ? (
                      <details className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                        <summary className="cursor-pointer font-medium text-slate-700">
                          解析报告
                        </summary>
                        <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
                          <p>
                            覆盖率：
                            {report.coverage != null
                              ? `${Math.round(report.coverage * 100)}%`
                              : "—"}
                          </p>
                          <p>
                            页数：{report.total_pages ?? "—"}，已解析{" "}
                            {report.parsed_pages ?? 0}
                          </p>
                          <p>OCR 页数：{report.ocr_pages ?? 0}</p>
                          <p>DOCX 内嵌图片：{report.docx_image_count ?? 0}</p>
                          {report.block_count != null ? (
                            <p>文本块：{report.block_count}</p>
                          ) : null}
                          {report.failed_pages?.length ? (
                            <p>失败页：{report.failed_pages.join(", ")}</p>
                          ) : null}
                          {report.low_text_pages?.length ? (
                            <p>低文本页：{report.low_text_pages.join(", ")}</p>
                          ) : null}
                        </div>
                        {report.warnings?.length ? (
                          <ul className="mt-2 list-disc space-y-1 pl-4 text-amber-700">
                            {report.warnings.map((warning, index) => (
                              <li key={index}>{warning}</li>
                            ))}
                          </ul>
                        ) : null}
                        {report.error_message ? (
                          <p className="mt-2 text-rose-600">
                            {report.error_code
                              ? `${report.error_code}: `
                              : ""}
                            {report.error_message}
                          </p>
                        ) : null}
                      </details>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>AI 建议</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              从拜访纪要与已解析附件提取字段，生成可逐项审阅的 Diff。
            </p>
          </div>
          <Button onClick={() => analyze.mutate()} loading={analyze.isPending}>
            <Sparkles className="h-4 w-4" />
            开始 AI 分析
          </Button>
        </CardHeader>
        <CardContent>
          {agentError ? <Alert>{agentError}</Alert> : null}
          {agentRuns.error ? <Alert>{agentRuns.error.message}</Alert> : null}
          {agentRuns.isLoading ? (
            <Skeleton className="h-20 w-full" />
          ) : (agentRuns.data ?? []).length === 0 ? (
            <EmptyState
              title="还没有 AI 建议"
              description="启动分析后，字段级建议、证据与校验提示会显示在这里。"
            />
          ) : (
            <ul className="space-y-3">
              {(agentRuns.data ?? []).slice(0, 5).map((run) => {
                const errorMessage = (
                  run.output?.error as { message?: string } | undefined
                )?.message;
                return (
                  <li
                    key={run.id}
                    className="rounded-xl border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div>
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
                          <span className="text-xs text-slate-400">
                            {formatDateTime(run.created_at)}
                          </span>
                          {run.usage ? (
                            <span className="text-xs text-slate-400">
                              · {run.usage.total_tokens.toLocaleString()} tokens
                              {run.cost
                                ? ` · ${run.cost_currency ?? ""} ${Number(run.cost).toFixed(4)}`
                                : ""}
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-1.5 text-xs text-slate-500">
                          {run.status === "queued" || run.status === "running"
                            ? "AI 正在分析，稍后自动刷新。"
                            : run.status === "failed"
                              ? errorMessage ?? "分析失败，可重新发起。"
                              : run.review_status === "pending"
                                ? "建议已生成，等待人工确认。"
                                : "该建议已完成审阅。"}
                        </p>
                      </div>
                      <Link
                        href={`/agent-runs/${run.id}`}
                        className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700"
                      >
                        {run.status === "completed" &&
                        run.review_status === "pending"
                          ? "审阅建议"
                          : "查看详情"}
                        <ChevronRight className="h-4 w-4" />
                      </Link>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      <VisitForm
        open={editOpen}
        onClose={() => setEditOpen(false)}
        visit={visit}
      />
    </div>
  );
}
