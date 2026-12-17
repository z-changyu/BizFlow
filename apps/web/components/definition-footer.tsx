"use client";

import { BookOpen } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import { NUM_CLASS } from "@/components/data-cell";
import { formatDateTime } from "@/lib/format";
import { useDashboardDefinitions } from "@/lib/hooks";
import type { MetricDefinition } from "@/lib/types";

function groupByModule(items: MetricDefinition[]): Array<[string, MetricDefinition[]]> {
  const map = new Map<string, MetricDefinition[]>();
  for (const item of items) {
    const list = map.get(item.module) ?? [];
    list.push(item);
    map.set(item.module, list);
  }
  return [...map.entries()];
}

/** Metric formulas, sources and exclusions, so no number needs guessing. */
export function DefinitionFooter({
  periodLabel,
}: {
  periodLabel?: string;
}) {
  const query = useDashboardDefinitions();
  if (query.isLoading) return <Skeleton className="h-32 w-full" />;
  if (query.error || !query.data) return null;
  const data = query.data;
  const groups = groupByModule(data.items);

  return (
    <Card data-testid="definition-footer">
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-indigo-600" />
            口径与数据源
          </CardTitle>
          <p className="mt-1 text-xs text-slate-500">
            {periodLabel ? `统计期间 ${periodLabel} · ` : ""}
            数据更新日期 {formatDateTime(data.generated_at)} · 金额单位{" "}
            {data.amount_unit} · 币种 {data.currency}
          </p>
        </div>
        <span className={`text-[11px] text-slate-400 ${NUM_CLASS}`}>
          {Object.entries(data.versions)
            .map(([key, value]) => `${key} ${value}`)
            .join(" · ")}
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        <ul className="space-y-1 text-xs leading-5 text-slate-500">
          {data.notes.map((note) => (
            <li key={note}>· {note}</li>
          ))}
        </ul>
        <div className="space-y-3">
          {groups.map(([module, items]) => (
            <details key={module} className="group rounded-xl border border-slate-200">
              <summary className="cursor-pointer list-none px-4 py-2.5 text-xs font-semibold text-slate-700">
                {module}（{items.length} 项）
              </summary>
              <div className="overflow-x-auto border-t border-slate-100">
                <table className="min-w-full text-left text-xs">
                  <caption className="sr-only">{module} 指标口径与数据源</caption>
                  <thead>
                    <tr className="text-slate-400">
                      <th scope="col" className="px-4 py-2 font-medium">
                        指标
                      </th>
                      <th scope="col" className="px-4 py-2 font-medium">
                        计算口径
                      </th>
                      <th scope="col" className="px-4 py-2 font-medium">
                        数据来源
                      </th>
                      <th scope="col" className="px-4 py-2 font-medium">
                        排除与注意
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {items.map((item) => (
                      <tr key={item.key} className="align-top">
                        <td className="px-4 py-2 font-medium text-slate-700">
                          {item.label}
                        </td>
                        <td className="px-4 py-2 text-slate-600">{item.formula}</td>
                        <td className="px-4 py-2 text-slate-500">{item.source}</td>
                        <td className="px-4 py-2 text-slate-500">
                          {item.exclusions ?? "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
