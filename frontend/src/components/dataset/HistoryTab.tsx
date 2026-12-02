"use client";

import { Loader2, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cx, timeAgo } from "@/lib/format";
import type { QueryLog } from "@/lib/types";

const STATUS = {
  success: "text-emerald-600 dark:text-emerald-400",
  error: "text-red-600 dark:text-red-400",
  rejected: "text-red-600 dark:text-red-400",
  unanswerable: "text-amber-600 dark:text-amber-400",
};

export default function HistoryTab({ datasetId, onOpenInEditor }: { datasetId: number; onOpenInEditor: (sql: string) => void }) {
  const [items, setItems] = useState<QueryLog[] | null>(null);

  useEffect(() => {
    api.history(datasetId).then(setItems).catch(() => setItems([]));
  }, [datasetId]);

  if (!items) return <Loader2 className="mx-auto animate-spin text-fg-faint" />;
  if (!items.length) return <p className="text-center text-sm text-fg-faint">No queries yet. Ask a question or run some SQL.</p>;

  return (
    <div className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface">
      {items.map((q) => (
        <div key={q.id} className="flex items-start gap-4 p-4 transition hover:bg-fg/[0.02]">
          <span className="mt-0.5 w-8 shrink-0 font-mono text-[10px] uppercase tracking-wider text-fg-faint">{q.source === "nl" ? "ask" : "sql"}</span>
          <div className="min-w-0 flex-1">
            <p className="text-sm text-fg">{q.question ?? "Manual SQL query"}</p>
            {q.sql && <p className="mt-1 truncate font-mono text-xs text-fg-faint">{q.sql.replace(/\s+/g, " ")}</p>}
            {q.answer && <p className="mt-1.5 text-sm text-fg-muted">{q.answer}</p>}
            <div className="mt-2 flex flex-wrap items-center gap-3 font-mono text-[11px] text-fg-faint">
              <span className={STATUS[q.status]}>● {q.status}</span>
              <span>{q.row_count.toLocaleString()} rows</span>
              <span>{(q.latency_ms / 1000).toFixed(1)}s</span>
              {q.attempts > 1 && <span className="text-amber-600 dark:text-amber-400/80">{q.attempts} attempts</span>}
              {q.feedback === 1 && <ThumbsUp size={11} className="text-emerald-600 dark:text-emerald-400" />}
              {q.feedback === -1 && <ThumbsDown size={11} className="text-red-600 dark:text-red-400" />}
              <span>{timeAgo(q.created_at)}</span>
            </div>
          </div>
          {q.sql && (
            <button
              onClick={() => onOpenInEditor(q.sql!)}
              className={cx("shrink-0 rounded-md border border-line px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-fg-muted hover:border-signal/40 hover:text-fg")}
            >
              open
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
