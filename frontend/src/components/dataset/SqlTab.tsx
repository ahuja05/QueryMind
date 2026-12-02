"use client";

import { Loader2, Play } from "lucide-react";
import { useState } from "react";
import ResultPanel from "../ResultPanel";
import { api } from "@/lib/api";
import type { DatasetDetail, QueryResult } from "@/lib/types";

export default function SqlTab({
  dataset,
  sql,
  onSqlChange,
}: {
  dataset: DatasetDetail;
  sql: string;
  onSqlChange: (s: string) => void;
}) {
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async () => {
    if (!sql.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      setResult(await api.runSql(dataset.id, sql));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  };

  const lines = Math.max(sql.split("\n").length, 10);

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_260px]">
      <div className="space-y-4">
        <div className="overflow-hidden rounded-xl border border-line bg-page focus-within:border-signal/40">
          <div className="flex items-center justify-between border-b border-line bg-surface px-4 py-2">
            <span className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">postgresql · read-only · ctrl+enter</span>
            <button
              onClick={run}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-md bg-signal px-3 py-1 text-xs font-medium text-on-signal hover:bg-signal-soft disabled:opacity-60"
            >
              {busy ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />} Run
            </button>
          </div>
          <div className="flex">
            <div className="select-none border-r border-line px-3 py-4 text-right font-mono text-xs leading-relaxed text-fg-faint">
              {Array.from({ length: lines }, (_, i) => (
                <div key={i}>{i + 1}</div>
              ))}
            </div>
            <textarea
              value={sql}
              onChange={(e) => onSqlChange(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                  e.preventDefault();
                  run();
                }
              }}
              spellCheck={false}
              rows={lines}
              className="block w-full resize-none bg-transparent px-4 py-4 font-mono text-xs leading-relaxed text-fg caret-signal outline-none"
            />
          </div>
        </div>
        {error && <p className="rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">{error}</p>}
        {result && <ResultPanel key={result.id} result={result} />}
      </div>

      <aside className="h-fit rounded-xl border border-line bg-surface p-4">
        <h3 className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">table</h3>
        <button onClick={() => onSqlChange(`SELECT *\nFROM ${dataset.table_name}\nLIMIT 50;`)} className="mt-1.5 font-mono text-sm text-signal hover:underline">
          {dataset.table_name}
        </button>
        <h3 className="mt-5 font-mono text-[11px] uppercase tracking-wider text-fg-faint">columns</h3>
        <ul className="mt-2 space-y-1.5">
          {dataset.columns.map((c) => (
            <li key={c.name} className="flex items-center justify-between gap-2 font-mono text-xs">
              <button
                onClick={() => onSqlChange(sql + (sql.endsWith(" ") || !sql ? "" : " ") + c.name)}
                className="truncate text-fg-muted hover:text-signal"
                title={c.original}
              >
                {c.name}
              </button>
              <span className="shrink-0 text-fg-faint">{c.type}</span>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
