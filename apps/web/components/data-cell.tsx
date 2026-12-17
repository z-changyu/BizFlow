"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { cn } from "@/components/ui";

/** Numeric columns must not jitter while values change. */
export const NUM_CLASS = "tabular-nums";

/** Unknown is not zero: render an em dash and never a 0. */
export function Missing({ className }: { className?: string }) {
  return (
    <span className={cn("text-slate-300", className)} aria-label="无数据">
      —
    </span>
  );
}

/** Marks an aggregate computed from partially filled data. */
export function PartialMark({ className }: { className?: string }) {
  return (
    <span className={cn("ml-1 text-[11px] text-amber-600", className)}>
      （不完整）
    </span>
  );
}

export function NumCell({
  value,
  format,
  className,
}: {
  value: number | string | null | undefined;
  format?: (value: number | string) => string;
  className?: string;
}) {
  if (value === null || value === undefined || value === "") {
    return <Missing className={className} />;
  }
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) {
    return <span className={className}>{String(value)}</span>;
  }
  const text = format
    ? format(value)
    : numeric.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
  return (
    <span
      className={cn(NUM_CLASS, numeric === 0 && "text-slate-300", className)}
    >
      {text}
    </span>
  );
}

export function YoyPill({
  rate,
  tip,
  className,
}: {
  rate: number | null;
  tip?: string;
  className?: string;
}) {
  if (rate === null || !Number.isFinite(rate)) {
    return (
      <span
        className={cn(
          "inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500",
          className,
        )}
        title={tip ?? "无同期基数"}
      >
        无同比
      </span>
    );
  }
  const up = rate >= 0;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold",
        up ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700",
        className,
      )}
      title={tip}
    >
      <i className="not-italic text-[9px]">{up ? "▲" : "▼"}</i>
      {Math.abs(rate * 100).toFixed(1)}%
    </span>
  );
}

export function Pager({
  total,
  limit,
  offset,
  onChange,
  label = "条记录",
  className,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (nextOffset: number) => void;
  label?: string;
  className?: string;
}) {
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + limit, total);
  const canPrev = offset > 0;
  const canNext = offset + limit < total;
  return (
    <div
      className={cn(
        "flex flex-wrap items-center justify-between gap-2 pt-3 text-xs text-slate-500",
        className,
      )}
    >
      <span className={NUM_CLASS}>
        共 {total} {label} · {pageStart}–{pageEnd}
      </span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => onChange(Math.max(0, offset - limit))}
          disabled={!canPrev}
          className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 px-2.5 text-slate-600 transition hover:bg-slate-50 disabled:cursor-default disabled:opacity-40"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          上一页
        </button>
        <button
          type="button"
          onClick={() => onChange(offset + limit)}
          disabled={!canNext}
          className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 px-2.5 text-slate-600 transition hover:bg-slate-50 disabled:cursor-default disabled:opacity-40"
        >
          下一页
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
