"use client";

import { Loader2, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import InsightCard from "../InsightCard";
import { TextGenerateEffect } from "../ui/text-generate-effect";
import { api } from "@/lib/api";
import type { DatasetDetail, Insight } from "@/lib/types";

const WIDE_KINDS = new Set(["trend", "correlation"]);

/**
 * Order cards for a 2-column grid without orphans: wide charts span both columns, normal
 * cards go in pairs, and an odd card out is widened. The overview is shown as a stat strip.
 */
function layout(items: Insight[]): { item: Insight; wide: boolean }[] {
  const cards = items.filter((it) => it.kind !== "overview");
  const wides = cards.filter((it) => WIDE_KINDS.has(it.kind));
  const normals = cards.filter((it) => !WIDE_KINDS.has(it.kind));
  const out: { item: Insight; wide: boolean }[] = [];
  if (wides[0]) out.push({ item: wides[0], wide: true });
  const half = Math.ceil(normals.length / 4) * 2; // even split point
  normals.slice(0, half).forEach((item) => out.push({ item, wide: false }));
  wides.slice(1).forEach((item) => out.push({ item, wide: true }));
  const rest = normals.slice(half);
  rest.forEach((item, i) => out.push({ item, wide: rest.length % 2 === 1 && i === rest.length - 1 }));
  return out;
}

function OverviewStrip({ dataset }: { dataset: DatasetDetail }) {
  const cols = dataset.profile?.columns ?? [];
  const count = (role: string) => cols.filter((c) => c.role === role).length;
  const cells: [string, string][] = [
    ["rows", dataset.row_count.toLocaleString()],
    ["columns", String(dataset.column_count)],
    ["measures", String(count("measure"))],
    ["categories", String(count("category"))],
    ["date columns", String(count("date"))],
  ];
  return (
    <div className="grid grid-cols-2 overflow-hidden rounded-xl border border-line sm:grid-cols-5 sm:divide-x sm:divide-line">
      {cells.map(([label, value]) => (
        <div key={label} className="bg-surface px-5 py-4">
          <div className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">{label}</div>
          <div className="mt-1 font-mono text-2xl tabular-nums text-fg">{value}</div>
        </div>
      ))}
    </div>
  );
}

export default function InsightsTab({
  dataset,
  onUpdate,
  onOpenInEditor,
}: {
  dataset: DatasetDetail;
  onUpdate: (d: DatasetDetail) => void;
  onOpenInEditor: (sql: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const insights = dataset.insights;
  // The summary is written by the LLM after the page loads, so insights never wait on it.
  const [summaryPending, setSummaryPending] = useState(Boolean(insights && !insights.summary));
  const needsSummary = Boolean(insights && !insights.summary);

  useEffect(() => {
    if (!needsSummary) return;
    let cancelled = false;
    api
      .summary(dataset.id)
      .then(({ summary }) => {
        if (!cancelled && summary && dataset.insights) onUpdate({ ...dataset, insights: { ...dataset.insights, summary } });
      })
      .catch(() => {})
      .finally(() => !cancelled && setSummaryPending(false));
    return () => {
      cancelled = true;
    };
  }, [needsSummary, dataset, onUpdate]);

  const refresh = async () => {
    setBusy(true);
    try {
      onUpdate(await api.reanalyze(dataset.id));
      setSummaryPending(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {(insights?.summary || summaryPending) && (
        <div className="relative overflow-hidden rounded-2xl border border-signal/20 bg-gradient-to-br from-signal/[0.07] via-panel to-panel p-6">
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-signal">executive summary</p>
          {insights?.summary ? (
            <TextGenerateEffect
              words={insights.summary}
              filter={false}
              duration={0.25}
              className="font-normal"
              textClassName="text-base leading-relaxed tracking-normal text-fg dark:text-fg sm:text-[17px]"
            />
          ) : (
            <div className="mt-4 space-y-2.5">
              <div className="h-3 w-full animate-pulse rounded bg-fg/[0.06]" />
              <div className="h-3 w-4/5 animate-pulse rounded bg-fg/[0.06]" />
            </div>
          )}
        </div>
      )}
      <div className="flex items-center justify-between">
        <p className="font-mono text-xs text-fg-faint">
          {insights?.items.length ?? 0} findings · each backed by a query you can open
        </p>
        <button
          onClick={refresh}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-md border border-line px-3 py-1.5 font-mono text-[11px] uppercase tracking-wider text-fg-muted hover:border-fg/20 hover:text-fg disabled:opacity-60"
        >
          {busy ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />} re-analyse
        </button>
      </div>
      {dataset.profile && <OverviewStrip dataset={dataset} />}
      <div className="grid gap-4 lg:grid-cols-2">
        {layout(insights?.items ?? []).map(({ item, wide }, i) => (
          <InsightCard key={item.id} index={i} insight={item} onOpenInEditor={onOpenInEditor} wide={wide} />
        ))}
      </div>
    </div>
  );
}
