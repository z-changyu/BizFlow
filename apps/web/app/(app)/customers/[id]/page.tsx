"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CalendarPlus,
  Mail,
  Pencil,
  Phone,
  Plus,
  Target,
  Trash2,
  UserPlus,
} from "lucide-react";

import { ContactForm } from "@/components/forms/contact-form";
import { CustomerForm } from "@/components/forms/customer-form";
import { OpportunityForm } from "@/components/forms/opportunity-form";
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
  cn,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  STAGE_BADGES,
  STAGE_LABELS,
  VISIT_STATUS_LABELS,
} from "@/lib/constants";
import { formatAmount, formatDateTime } from "@/lib/format";
import {
  useContacts,
  useOpportunities,
  useUserMap,
  useVisits,
} from "@/lib/hooks";
import type { Contact, Customer } from "@/lib/types";

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [contactOpen, setContactOpen] = useState(false);
  const [editingContact, setEditingContact] = useState<Contact | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [visitOpen, setVisitOpen] = useState(false);
  const [opportunityOpen, setOpportunityOpen] = useState(false);

  const customerQuery = useQuery({
    queryKey: ["customers", id],
    queryFn: () => apiFetch<Customer>(`/customers/${id}`),
    enabled: Boolean(id),
  });
  const contacts = useContacts(id);
  const visits = useVisits({ customer_id: id });
  const opportunities = useOpportunities({ customer_id: id });
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  const removeContact = useMutation({
    mutationFn: (contactId: string) =>
      apiFetch<void>(`/contacts/${contactId}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteError(null);
      void queryClient.invalidateQueries({ queryKey: ["contacts"] });
    },
    onError: (err) => {
      setDeleteError(
        err instanceof ApiError ? err.message : "删除联系人失败",
      );
    },
  });

  const customer = customerQuery.data;
  const contactMap = new Map(
    (contacts.data ?? []).map((contact) => [contact.id, contact.name]),
  );

  if (customerQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!customer) {
    return (
      <div className="space-y-4">
        <Alert>
          {customerQuery.error?.message ?? "客户不存在或不在当前数据范围内。"}
        </Alert>
        <Link
          href="/customers"
          className="inline-flex items-center gap-2 text-sm font-medium text-indigo-600"
        >
          <ArrowLeft className="h-4 w-4" />
          返回客户列表
        </Link>
      </div>
    );
  }

  const owner =
    customer.owner_user_id === user?.id
      ? "我"
      : userMap.get(customer.owner_user_id ?? "") ?? "—";

  return (
    <div className="space-y-6">
      {deleteError ? <Alert>{deleteError}</Alert> : null}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <Link
            href="/customers"
            className="mt-1 rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            aria-label="返回客户列表"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                {customer.name}
              </h1>
              <Badge tone={customer.status === "active" ? "emerald" : "slate"}>
                {customer.status === "active" ? "活跃" : "停用"}
              </Badge>
            </div>
            <p className="mt-1 text-sm text-slate-500">
              {[customer.industry, customer.region].filter(Boolean).join(" · ") ||
                "未填写行业与区域"}
              {" · "}
              负责人 {owner} · v{customer.version}
            </p>
          </div>
        </div>
        <Button variant="secondary" onClick={() => setEditOpen(true)}>
          <Pencil className="h-4 w-4" />
          编辑客户
        </Button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <MiniStat label="联系人" value={contacts.data?.length ?? 0} />
        <MiniStat label="拜访记录" value={visits.data?.length ?? 0} />
        <MiniStat label="商机" value={opportunities.data?.length ?? 0} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>联系人</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                客户侧的关键角色与联系方式
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                setEditingContact(null);
                setContactOpen(true);
              }}
            >
              <UserPlus className="h-3.5 w-3.5" />
              新增
            </Button>
          </CardHeader>
          <CardContent>
            {contacts.isLoading ? (
              <Skeleton className="h-24 w-full" />
            ) : (contacts.data ?? []).length === 0 ? (
              <EmptyState
                title="还没有联系人"
                description="添加联系人后，拜访可以关联到具体对接人。"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {(contacts.data ?? []).map((contact) => (
                  <li key={contact.id} className="py-3">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <p className="text-sm font-medium text-slate-800">
                          {contact.name}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {[contact.title, contact.decision_role]
                            .filter(Boolean)
                            .join(" · ") || "未填写职位"}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setEditingContact(contact);
                          setContactOpen(true);
                        }}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        编辑
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          if (
                            window.confirm(
                              `确认删除联系人「${contact.name}」？`,
                            )
                          ) {
                            removeContact.mutate(contact.id);
                          }
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        删除
                      </Button>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-500">
                      {contact.email ? (
                        <span className="inline-flex items-center gap-1">
                          <Mail className="h-3 w-3" />
                          {contact.email}
                        </span>
                      ) : null}
                      {contact.phone ? (
                        <span className="inline-flex items-center gap-1">
                          <Phone className="h-3 w-3" />
                          {contact.phone}
                        </span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>拜访记录</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                纪要会保留在客户时间线中
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setVisitOpen(true)}
            >
              <CalendarPlus className="h-3.5 w-3.5" />
              记录
            </Button>
          </CardHeader>
          <CardContent>
            {visits.isLoading ? (
              <Skeleton className="h-24 w-full" />
            ) : (visits.data ?? []).length === 0 ? (
              <EmptyState
                title="还没有拜访"
                description="记录第一次沟通，后续可作为 AI 分析的证据。"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {(visits.data ?? []).map((visit) => (
                  <li key={visit.id} className="py-3">
                    <div className="flex items-center justify-between gap-3">
                      <div className="text-xs text-slate-600">
                        {formatDateTime(visit.visit_at)}
                        {visit.primary_contact_id
                          ? ` · ${contactMap.get(visit.primary_contact_id) ?? "联系人"}`
                          : ""}
                      </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Link
                        href={`/visits/${visit.id}`}
                        className="text-[11px] font-medium text-indigo-600 hover:text-indigo-700"
                      >
                        附件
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
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] leading-5 text-slate-500">
                      {visit.raw_notes || "暂无纪要"}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>商机</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              固定五阶段漏斗，金额与签约时间在编辑中整组提交
            </p>
          </div>
          <div className="flex gap-2">
            <Link
              href="/opportunities"
              className="inline-flex h-8 items-center rounded-lg px-3 text-xs font-medium text-slate-600 transition hover:bg-slate-100"
            >
              打开 Kanban
            </Link>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setOpportunityOpen(true)}
            >
              <Plus className="h-3.5 w-3.5" />
              新建商机
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {opportunities.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : (opportunities.data ?? []).length === 0 ? (
            <EmptyState
              title="还没有商机"
              description="为这个客户创建第一个商机，从初步接触开始。"
            />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {(opportunities.data ?? []).map((opportunity) => (
                <div
                  key={opportunity.id}
                  className="rounded-xl border border-slate-200 bg-white p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-slate-900">
                        {opportunity.name}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {formatAmount(opportunity)}
                      </p>
                    </div>
                    <span
                      className={cn(
                        "shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-medium",
                        STAGE_BADGES[opportunity.stage_code],
                      )}
                    >
                      {STAGE_LABELS[opportunity.stage_code]}
                    </span>
                  </div>
                  <p className="mt-3 inline-flex items-center gap-1 text-[11px] text-slate-400">
                    <Target className="h-3 w-3" />
                    {opportunity.expected_close_start
                      ? `${opportunity.expected_close_start} ~ ${opportunity.expected_close_end}`
                      : "签约时间待确认"}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <CustomerForm
        open={editOpen}
        onClose={() => setEditOpen(false)}
        customer={customer}
      />
      <ContactForm
        open={contactOpen}
        onClose={() => {
          setContactOpen(false);
          setEditingContact(null);
        }}
        customerId={id}
        contact={editingContact}
      />
      <VisitForm
        open={visitOpen}
        onClose={() => setVisitOpen(false)}
        customerId={id}
      />
      <OpportunityForm
        open={opportunityOpen}
        onClose={() => setOpportunityOpen(false)}
        defaultCustomerId={id}
      />
    </div>
  );
}

function MiniStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
    </div>
  );
}
