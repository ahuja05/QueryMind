import { cx, formatCell, formatNumber } from "@/lib/format";
import type { ColumnProfile, DatasetDetail } from "@/lib/types";

function Bars({ items }: { items: { label: string; count: number }[] }) {
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <div className="space-y-1.5">
      {items.map((it, i) => (
        <div key={i} className="grid grid-cols-[88px_1fr_44px] items-center gap-2 font-mono text-[11px]">
          <span className="truncate text-fg-muted" title={it.label}>
            {it.label}
          </span>
          <div className="h-1.5 rounded-full bg-fg/[0.05]">
            <div className="h-1.5 rounded-full bg-signal/80" style={{ width: `${(100 * it.count) / max}%` }} />
          </div>
          <span className="text-right tabular-nums text-fg-faint">{formatNumber(it.count, "compact")}</span>
        </div>
      ))}
    </div>
  );
}

function Histogram({ bins }: { bins: { bin: string; count: number }[] }) {
  const max = Math.max(...bins.map((b) => b.count), 1);
  return (
    <div>
      <div className="flex h-14 items-end gap-[3px]">
        {bins.map((b, i) => (
          <div key={i} className="flex-1 rounded-t-[2px] bg-signal/70 hover:bg-signal" style={{ height: `${Math.max((100 * b.count) / max, 3)}%` }} title={`${b.bin}: ${b.count}`} />
        ))}
      </div>
      <div className="mt-1.5 flex justify-between font-mono text-[10px] text-fg-faint">
        <span>{bins[0]?.bin}</span>
        <span>{bins[bins.length - 1]?.bin}+</span>
      </div>
    </div>
  );
}

function ColumnCard({ c }: { c: ColumnProfile }) {
  const stats: [string, string][] = [
    ["distinct", formatNumber(c.distinct)],
    ["missing", `${c.null_pct}%`],
  ];
  if (c.mean != null) stats.push(["mean", formatNumber(c.mean)], ["median", formatNumber(c.p50)]);
  if (c.min != null) stats.push(["min", formatCell(c.min)], ["max", formatCell(c.max)]);
  if (c.avglen != null) stats.push(["avg len", formatNumber(c.avglen)]);

  return (
    <div className="rounded-xl border border-line bg-surface p-4 transition hover:border-fg/15">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-mono text-sm text-fg">{c.name}</p>
          {c.original !== c.name && <p className="truncate text-xs text-fg-faint">“{c.original}”</p>}
        </div>
        <div className="flex shrink-0 gap-1 font-mono text-[10px] uppercase">
          <span className="rounded border border-line px-1.5 py-0.5 text-fg-muted">{c.type}</span>
          <span className="rounded border border-signal/30 px-1.5 py-0.5 text-signal">{c.role.replace("_", " ")}</span>
        </div>
      </div>
      <dl className="mt-4 grid grid-cols-3 gap-x-3 gap-y-2">
        {stats.map(([k, v]) => (
          <div key={k}>
            <dt className="font-mono text-[10px] uppercase tracking-wider text-fg-faint">{k}</dt>
            <dd className={cx("truncate font-mono text-[13px] tabular-nums", k === "missing" && c.null_pct >= 5 ? "text-amber-600 dark:text-amber-400" : "text-fg")} title={v}>
              {v}
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-4">
        {c.histogram ? <Histogram bins={c.histogram} /> : c.top_values ? <Bars items={c.top_values.map((t) => ({ label: t.value, count: t.count }))} /> : null}
      </div>
    </div>
  );
}

export default function ProfileTab({ dataset }: { dataset: DatasetDetail }) {
  const p = dataset.profile;
  if (!p) return <p className="text-sm text-fg-faint">No profile available.</p>;
  const withNulls = p.columns.filter((c) => c.nulls > 0).length;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 overflow-hidden rounded-xl border border-line sm:grid-cols-4 sm:divide-x sm:divide-line">
        <Cell label="rows" value={p.row_count.toLocaleString()} />
        <Cell label="columns" value={String(p.column_count)} />
        <Cell label="duplicate rows" value={p.duplicate_rows.toLocaleString()} warn={p.duplicate_rows > 0} />
        <Cell label="columns with gaps" value={String(withNulls)} warn={withNulls > 0} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {p.columns.map((c) => (
          <ColumnCard key={c.name} c={c} />
        ))}
      </div>
    </div>
  );
}

function Cell({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className="bg-surface px-5 py-4">
      <div className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">{label}</div>
      <div className={cx("mt-1 font-mono text-2xl tabular-nums", warn ? "text-amber-600 dark:text-amber-400" : "text-fg")}>{value}</div>
    </div>
  );
}
