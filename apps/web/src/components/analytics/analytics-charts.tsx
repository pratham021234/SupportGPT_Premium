"use client";

import React from "react";
import type { BreakdownItem, TimeSeriesPoint } from "@/types/analytics";

export interface SeriesConfig {
  key: string;
  label: string;
  colorClass: string;
  dotClass: string;
}

interface MultiSeriesBarChartProps {
  title: string;
  subtitle?: string;
  series: TimeSeriesPoint[];
  configs: SeriesConfig[];
  emptyMessage?: string;
  valueFormatter?: (val: number) => string;
}

export function MultiSeriesBarChart({
  title,
  subtitle,
  series,
  configs,
  emptyMessage = "No telemetry events recorded in this reporting window.",
  valueFormatter = (v) => String(v),
}: MultiSeriesBarChartProps) {
  const hasAnyValues = series.some((pt) =>
    configs.some((c) => (pt.values?.[c.key] ?? 0) > 0),
  );
  const maxVal = Math.max(
    1,
    ...series.flatMap((pt) => configs.map((c) => Number(pt.values?.[c.key] ?? 0))),
  );

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{title}</h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
          {configs.map((cfg) => (
            <div key={cfg.key} className="flex items-center gap-1.5">
              <span className={`inline-block h-2.5 w-2.5 rounded-sm ${cfg.dotClass}`} />
              <span>{cfg.label}</span>
            </div>
          ))}
        </div>
      </div>

      {!series.length || !hasAnyValues ? (
        <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
          {emptyMessage}
        </div>
      ) : (
        <div className="space-y-2">
          <div
            role="img"
            aria-label={`${title} bar chart`}
            className="flex h-48 items-end gap-1.5 overflow-x-auto border-b border-slate-100 px-1 pt-4 pb-2 dark:border-slate-800"
          >
            {series.map((pt, idx) => (
              <div
                key={pt.bucket || idx}
                className="group flex h-full min-w-[26px] flex-1 flex-col items-center justify-end gap-1"
                title={`${pt.label}: ${configs
                  .map((c) => `${c.label}=${valueFormatter(pt.values?.[c.key] ?? 0)}`)
                  .join(", ")}`}
              >
                <div className="flex h-full w-full items-end justify-center gap-0.5">
                  {configs.map((c) => {
                    const val = Number(pt.values?.[c.key] ?? 0);
                    const pct = val > 0 ? Math.max(8, Math.round((val / maxVal) * 100)) : 0;
                    return (
                      <div
                        key={c.key}
                        style={{ height: `${pct}%` }}
                        className={`w-full max-w-[14px] rounded-t transition-all ${
                          val > 0 ? c.colorClass : "bg-transparent"
                        }`}
                      />
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
          <div className="flex justify-between px-1 font-mono text-[10px] text-slate-400 dark:text-slate-500">
            <span>{series[0]?.label ?? ""}</span>
            {series.length > 2 && (
              <span>{series[Math.floor(series.length / 2)]?.label ?? ""}</span>
            )}
            <span>{series[series.length - 1]?.label ?? ""}</span>
          </div>
        </div>
      )}
    </div>
  );
}

interface BreakdownBarListProps {
  title: string;
  items: BreakdownItem[];
  emptyMessage?: string;
  accentClass?: string;
}

export function BreakdownBarList({
  title,
  items,
  emptyMessage = "No breakdown data available in selected window.",
  accentClass = "bg-indigo-500 dark:bg-indigo-400",
}: BreakdownBarListProps) {
  const maxCount = Math.max(1, ...items.map((item) => item.count));

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <h3 className="mb-3.5 text-sm font-semibold text-slate-900 dark:text-white">{title}</h3>
      {!items.length ? (
        <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
          {emptyMessage}
        </p>
      ) : (
        <div className="space-y-2.5">
          {items.map((item) => {
            const widthPct = item.count > 0 ? Math.max(4, (item.count / maxCount) * 100) : 0;
            return (
              <div key={item.key} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="truncate font-medium text-slate-700 dark:text-slate-200">
                    {item.label}
                  </span>
                  <span className="ml-2 shrink-0 font-mono text-slate-500 dark:text-slate-400">
                    {item.count.toLocaleString()}
                    {item.share_percent !== null ? ` (${item.share_percent.toFixed(1)}%)` : ""}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    style={{ width: `${widthPct}%` }}
                    className={`h-full rounded-full transition-all ${accentClass}`}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
