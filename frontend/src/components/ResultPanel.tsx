"use client";

import { AlertCircle, Download, RefreshCw, ThumbsDown, ThumbsUp } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import ChartView, { rowsToData } from "./ChartView";
import DataTable from "./DataTable";
import SqlBlock from "./SqlBlock";
import { api } from "@/lib/api";
import { cx, formatNumber } from "@/lib/format";
import type { ChartType, QueryResult } from "@/lib/types";

function downloadCsv(columns: string[], rows: unknown[][]) {
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [columns.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "query_result.csv";
  a.click();
  URL.revokeObjectURL(url);
}

const STATUS_TITLE = {
  rejected: "Blocked by the SQL guard",
  unanswerable: "Can't answer that from this data",
  error: "Query failed",
  success: "",
};

export default function ResultPanel({
  result,
  onOpenInEditor,
}: {
  result: QueryResult;
  onOpenInEditor?: (sql: string) => void;
}) {
  const chart = result.chart;
  const chartable = chart && chart.type !== "kpi";
  const [view, setView] = useState<ChartType | "table">(chartable ? chart.type : "table");
  const [feedback, setFeedback] = useState(result.feedback);

  const vote = async (v: number) => {
    const next = feedback === v ? 0 : v;
    setFeedback(next);
    await api.feedback(result.id, next).catch(() => setFeedback(feedback));
  };

  if (result.status !== "success") {
    return (
      <div className="space-y-3 rounded-xl border border-red-500/20 bg-red-500/[0.04] p-4">
        <div className="flex items-start gap-2.5 text-sm">
          <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600 dark:text-red-400" />
          <div>
            <p className="font-medium text-red-700 dark:text-red-300">
              {STATUS_TITLE[result.status]}
              {result.attempts > 1 && ` after ${result.attempts} attempts`}
            </p>
            <p className="mt-0.5 text-red-700 dark:text-red-300/70">{result.error}</p>
          </div>
        </div>
        {result.sql && <SqlBlock sql={result.sql} label="last attempted sql" onOpenInEditor={onOpenInEditor} />}
      </div>
    );
  }

  const data = rowsToData(result.columns, result.rows);
  const views: (ChartType | "table")[] = [
    ...(chartable ? (chart.type === "scatter" ? (["scatter"] as const) : (["bar", "line", "pie"] as const)) : []),
    "table",
  ];

  return (
    <div className="space-y-4 rounded-xl border border-line bg-surface p-4 sm:p-5">
      {result.answer && <p className="text-[15px] leading-relaxed text-fg">{result.answer}</p>}
      {result.explanation && !result.answer && <p className="text-sm text-fg-muted">{result.explanation}</p>}

      {chart?.type === "kpi" ? (
        <div className="flex flex-wrap gap-3">
          {result.columns.map((c, i) => (
            <div key={c} className="rounded-lg border border-line bg-page px-5 py-3">
              <div className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">{c.replace(/_/g, " ")}</div>
              <div className="mt-1 font-mono text-3xl tabular-nums text-signal">{formatNumber(result.rows[0]?.[i])}</div>
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between">
            <div className="flex gap-0.5 rounded-lg border border-line bg-page p-0.5">
              {views.map((v) => (
                <button
                  key={v}
                  onClick={() => setView(v)}
                  className={cx(
                    "relative rounded-md px-3 py-1 font-mono text-[11px] uppercase tracking-wider",
                    view === v ? "text-fg" : "text-fg-faint hover:text-fg-muted",
                  )}
                >
                  {view === v && (
                    <motion.span layoutId={`view-${result.id}`} className="absolute inset-0 rounded-md bg-fg/[0.08]" />
                  )}
                  <span className="relative">{v}</span>
                </button>
              ))}
            </div>
            <span className="font-mono text-[11px] text-fg-faint">
              {result.row_count.toLocaleString()} rows{result.truncated && " · truncated"}
            </span>
          </div>
          {view === "table" || !chart ? (
            <DataTable columns={result.columns} rows={result.rows} maxHeight={340} />
          ) : (
            <ChartView chart={chart} data={data} type={view} />
          )}
        </>
      )}

      {result.sql && <SqlBlock sql={result.sql} onOpenInEditor={onOpenInEditor} />}

      <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-fg-faint">
        <div className="flex items-center gap-3">
          <span>{(result.latency_ms / 1000).toFixed(1)}s</span>
          {result.attempts > 1 && (
            <span className="flex items-center gap-1 text-amber-600 dark:text-amber-400/90">
              <RefreshCw size={11} /> self-corrected · {result.attempts} attempts
            </span>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button onClick={() => downloadCsv(result.columns, result.rows)} className="flex items-center gap-1 rounded px-2 py-1 hover:bg-fg/5 hover:text-fg">
            <Download size={12} /> csv
          </button>
          {result.source === "nl" && (
            <>
              <button onClick={() => vote(1)} className={cx("rounded p-1.5 hover:bg-fg/5", feedback === 1 && "text-emerald-600 dark:text-emerald-400")} title="Correct">
                <ThumbsUp size={13} />
              </button>
              <button onClick={() => vote(-1)} className={cx("rounded p-1.5 hover:bg-fg/5", feedback === -1 && "text-red-600 dark:text-red-400")} title="Wrong">
                <ThumbsDown size={13} />
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
