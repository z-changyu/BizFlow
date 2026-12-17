import type { Opportunity } from "@/lib/types";

const dateTimeFormatter = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

const dateFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

export function formatDateTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateTimeFormatter.format(date);
}

export function formatDate(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

function compactAmount(value: string | null): string {
  if (!value) return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  if (Math.abs(amount) >= 10000) {
    return `${(amount / 10000).toLocaleString("zh-CN", {
      maximumFractionDigits: 1,
    })} 万`;
  }
  return amount.toLocaleString("zh-CN");
}

/**
 * Missing values stay missing: null renders as an em dash instead of 0, so a
 * real zero and an unknown value never look the same.
 */
export function formatMoney(
  value: string | null | undefined,
  currency?: string,
): string {
  if (value === null || value === undefined || value === "") return "—";
  const prefix = currency ? `${currency} ` : "";
  return `${prefix}${compactAmount(value)}`;
}

/** Rate already expressed as a 0–1 ratio. */
export function formatRate(
  value: number | null | undefined,
  digits = 1,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(digits)}%`;
}

/** Value already expressed as a 0–100 percentage. */
export function formatPercent(
  value: number | null | undefined,
  digits = 1,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toFixed(digits)}%`;
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return value.toLocaleString("zh-CN");
}

export function formatDays(
  value: number | null | undefined,
  digits = 1,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toFixed(digits)} 天`;
}

export function formatAmount(opportunity: Opportunity): string {
  if (opportunity.amount_mode === "unknown") {
    return "金额待确认";
  }
  const currency = opportunity.amount_currency ?? "";
  if (opportunity.amount_mode === "single") {
    const suffix = opportunity.amount_is_estimate ? "（估算）" : "";
    return `${currency} ${compactAmount(opportunity.amount_value)}${suffix}`;
  }
  return `${currency} ${compactAmount(opportunity.amount_min_value)} – ${compactAmount(
    opportunity.amount_max_value,
  )}`;
}

export function formatClose(opportunity: Opportunity): string {
  if (
    opportunity.expected_close_precision === "unknown" ||
    !opportunity.expected_close_start
  ) {
    return "签约时间待确认";
  }
  return `${opportunity.expected_close_start} ~ ${opportunity.expected_close_end}`;
}

export function initials(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "?";
  return trimmed.slice(0, 2).toUpperCase();
}
