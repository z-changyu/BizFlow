"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Alert, Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import {
  VISIT_METHOD_LABELS,
  VISIT_PURPOSE_LABELS,
  VISIT_STATUS_LABELS,
} from "@/lib/constants";
import { localInputToIso, toLocalInput } from "@/lib/datetime";
import { useContacts, useCustomers, useOpportunities } from "@/lib/hooks";
import type { Visit, VisitMethod, VisitPurpose, VisitStatus } from "@/lib/types";

export function VisitForm({
  open,
  onClose,
  customerId,
  visit,
}: {
  open: boolean;
  onClose: () => void;
  customerId?: string;
  visit?: Visit | null;
}) {
  const queryClient = useQueryClient();
  const customersQuery = useCustomers();
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const contactsQuery = useContacts(selectedCustomerId || undefined);
  const opportunitiesQuery = useOpportunities({
    customer_id: selectedCustomerId || undefined,
  });
  const [contactId, setContactId] = useState("");
  const [opportunityId, setOpportunityId] = useState("");
  const [purpose, setPurpose] = useState<VisitPurpose | "">("");
  const [method, setMethod] = useState<VisitMethod | "">("");
  const [visitAt, setVisitAt] = useState("");
  const [status, setStatus] = useState<VisitStatus>("planned");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setSelectedCustomerId(
      visit?.customer_id ?? customerId ?? customersQuery.data?.[0]?.id ?? "",
    );
    setContactId(visit?.primary_contact_id ?? "");
    setOpportunityId(visit?.opportunity_id ?? "");
    setPurpose(visit?.purpose ?? "");
    setMethod(visit?.method ?? "");
    setVisitAt(toLocalInput(visit?.visit_at ?? new Date().toISOString()));
    setStatus(visit?.status ?? "planned");
    setNotes(visit?.raw_notes ?? "");
    setError(null);
    // customersQuery.data intentionally omitted: only seed the default on open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, visit, customerId]);

  const mutation = useMutation({
    mutationFn: async () => {
      const iso = localInputToIso(visitAt);
      if (!selectedCustomerId || !iso) {
        throw new ApiError(422, "validation_failed", "请选择客户并填写拜访时间");
      }
      const payload = {
        primary_contact_id: contactId || null,
        opportunity_id: opportunityId || null,
        purpose: purpose || null,
        method: method || null,
        visit_at: iso,
        raw_notes: notes.trim() || null,
        status,
      };
      if (visit) {
        return apiFetch<Visit>(`/visits/${visit.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      return apiFetch<Visit>("/visits", {
        method: "POST",
        body: JSON.stringify({ customer_id: selectedCustomerId, ...payload }),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["visits"] });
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

  const fixedCustomer = Boolean(customerId || visit);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={visit ? "编辑拜访" : "记录拜访"}
      description="拜访原文会保存在客户时间线中，后续可作为 AI 分析的证据来源。"
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button type="submit" form="visit-form" loading={mutation.isPending}>
            保存
          </Button>
        </>
      }
    >
      <form id="visit-form" className="space-y-4" onSubmit={onSubmit}>
        {error ? <Alert>{error}</Alert> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          {fixedCustomer ? null : (
            <Field label="客户">
              <Select
                value={selectedCustomerId}
                onChange={(event) => {
                  setSelectedCustomerId(event.target.value);
                  setContactId("");
                  setOpportunityId("");
                }}
                required
              >
                <option value="">请选择客户</option>
                {(customersQuery.data ?? []).map((customer) => (
                  <option key={customer.id} value={customer.id}>
                    {customer.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          <Field label="联系人">
            <Select
              value={contactId}
              onChange={(event) => setContactId(event.target.value)}
            >
              <option value="">不指定</option>
              {(contactsQuery.data ?? []).map((contact) => (
                <option key={contact.id} value={contact.id}>
                  {contact.name}
                  {contact.title ? ` · ${contact.title}` : ""}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="关联商机" hint="用于统计拜访到商机的转化。">
            <Select
              value={opportunityId}
              onChange={(event) => setOpportunityId(event.target.value)}
            >
              <option value="">暂不关联</option>
              {(opportunitiesQuery.data ?? []).map((opportunity) => (
                <option key={opportunity.id} value={opportunity.id}>
                  {opportunity.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="拜访目的">
            <Select
              value={purpose}
              onChange={(event) =>
                setPurpose(event.target.value as VisitPurpose | "")
              }
            >
              <option value="">未标注</option>
              {Object.entries(VISIT_PURPOSE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="拜访方式">
            <Select
              value={method}
              onChange={(event) =>
                setMethod(event.target.value as VisitMethod | "")
              }
            >
              <option value="">未标注</option>
              {Object.entries(VISIT_METHOD_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="拜访时间">
            <Input
              type="datetime-local"
              value={visitAt}
              onChange={(event) => setVisitAt(event.target.value)}
              required
            />
          </Field>
          <Field label="状态">
            <Select
              value={status}
              onChange={(event) => setStatus(event.target.value as VisitStatus)}
            >
              {Object.entries(VISIT_STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="拜访纪要" hint="记录客户需求、预算线索、下一步行动。">
          <Textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder="例如：客户计划明年上半年启动一期项目，预算约 80 万，需安排产品演示。"
            rows={5}
          />
        </Field>
      </form>
    </Modal>
  );
}
