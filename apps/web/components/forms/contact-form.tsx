"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Alert, Button, Field, Input, Modal } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import type { Contact } from "@/lib/types";

export function ContactForm({
  open,
  onClose,
  customerId,
  contact,
}: {
  open: boolean;
  onClose: () => void;
  customerId: string;
  contact?: Contact | null;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [decisionRole, setDecisionRole] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(contact?.name ?? "");
    setTitle(contact?.title ?? "");
    setEmail(contact?.email ?? "");
    setPhone(contact?.phone ?? "");
    setDecisionRole(contact?.decision_role ?? "");
    setError(null);
  }, [open, contact]);

  const mutation = useMutation({
    mutationFn: async () => {
      const payload = {
        name: name.trim(),
        title: title.trim() || null,
        email: email.trim() || null,
        phone: phone.trim() || null,
        decision_role: decisionRole.trim() || null,
      };
      if (contact) {
        return apiFetch<Contact>(`/contacts/${contact.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      return apiFetch<Contact>("/contacts", {
        method: "POST",
        body: JSON.stringify({ customer_id: customerId, ...payload }),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["contacts"] });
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
      title={contact ? "编辑联系人" : "新增联系人"}
      description="联系人归属于当前客户，不会单独出现在数据范围之外。"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button type="submit" form="contact-form" loading={mutation.isPending}>
            保存
          </Button>
        </>
      }
    >
      <form id="contact-form" className="space-y-4" onSubmit={onSubmit}>
        {error ? <Alert>{error}</Alert> : null}
        <Field label="姓名">
          <Input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="例如：张三"
            required
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="职位">
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="采购经理"
            />
          </Field>
          <Field label="决策角色">
            <Input
              value={decisionRole}
              onChange={(event) => setDecisionRole(event.target.value)}
              placeholder="决策人 / 影响者"
            />
          </Field>
          <Field label="邮箱">
            <Input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@company.com"
            />
          </Field>
          <Field label="电话">
            <Input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              placeholder="13800000000"
            />
          </Field>
        </div>
      </form>
    </Modal>
  );
}
