"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Alert, Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import type { Customer } from "@/lib/types";

export function CustomerForm({
  open,
  onClose,
  customer,
}: {
  open: boolean;
  onClose: () => void;
  customer?: Customer | null;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [region, setRegion] = useState("");
  const [status, setStatus] = useState<"active" | "inactive">("active");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(customer?.name ?? "");
    setIndustry(customer?.industry ?? "");
    setRegion(customer?.region ?? "");
    setStatus(customer?.status ?? "active");
    setError(null);
  }, [open, customer]);

  const mutation = useMutation({
    mutationFn: async () => {
      const payload = {
        name: name.trim(),
        industry: industry.trim() || null,
        region: region.trim() || null,
      };
      if (customer) {
        return apiFetch<Customer>(`/customers/${customer.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            base_version: customer.version,
            ...payload,
            status,
          }),
        });
      }
      return apiFetch<Customer>("/customers", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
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
      title={customer ? "编辑客户" : "新建客户"}
      description={
        customer
          ? `当前版本 v${customer.version}，保存时会做版本校验。`
          : "客户默认归属当前用户与团队。"
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button
            type="submit"
            form="customer-form"
            loading={mutation.isPending}
          >
            保存
          </Button>
        </>
      }
    >
      <form id="customer-form" className="space-y-4" onSubmit={onSubmit}>
        {error ? <Alert>{error}</Alert> : null}
        <Field label="客户名称">
          <Input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="例如：华东制造集团"
            required
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="行业">
            <Input
              value={industry}
              onChange={(event) => setIndustry(event.target.value)}
              placeholder="制造 / 能源 / 零售"
            />
          </Field>
          <Field label="区域">
            <Input
              value={region}
              onChange={(event) => setRegion(event.target.value)}
              placeholder="华东 / 华北"
            />
          </Field>
        </div>
        {customer ? (
          <Field label="状态">
            <Select
              value={status}
              onChange={(event) =>
                setStatus(event.target.value as "active" | "inactive")
              }
            >
              <option value="active">活跃</option>
              <option value="inactive">停用</option>
            </Select>
          </Field>
        ) : null}
      </form>
    </Modal>
  );
}
