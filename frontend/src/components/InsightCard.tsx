import ChartView from "./ChartView";
import SqlBlock from "./SqlBlock";
import { GlowingEffect } from "./ui/glowing-effect";
import { cx, rich } from "@/lib/format";
import type { Insight } from "@/lib/types";

const TONE = {
  info: { dot: "bg-fg-faint", label: "finding" },
  positive: { dot: "bg-emerald-400", label: "positive" },
  warning: { dot: "bg-amber-400", label: "attention" },
};

export default function InsightCard({
  insight,
  index,
  onOpenInEditor,
  wide,
}: {
  insight: Insight;
  index: number;
  onOpenInEditor?: (sql: string) => void;
  wide?: boolean;
}) {
  const tone = TONE[insight.severity] ?? TONE.info;
  return (
    <div className={cx("relative rounded-2xl border border-line p-1.5", wide && "lg:col-span-2")}>
      <GlowingEffect spread={40} glow={false} disabled={false} proximity={64} inactiveZone={0.01} borderWidth={2} />
      <div className="relative flex h-full flex-col gap-4 rounded-xl bg-surface p-5">
        <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-fg-faint">
          <span>{String(index + 1).padStart(2, "0")} / {insight.kind}</span>
          <span className="flex items-center gap-1.5">
            <span className={cx("h-1.5 w-1.5 rounded-full", tone.dot)} /> {tone.label}
          </span>
        </div>
        <div>
          <h3 className="text-[17px] font-medium tracking-tight text-fg">{insight.title}</h3>
          <p className="mt-1.5 text-sm leading-relaxed text-fg-muted [&_strong]:font-medium [&_strong]:text-fg">
            {rich(insight.text)}
          </p>
        </div>
        {insight.chart && insight.chart.type !== "kpi" && <ChartView chart={insight.chart} height={wide ? 280 : 220} />}
        {insight.sql && (
          <div className="mt-auto">
            <SqlBlock sql={insight.sql} label="query behind this" onOpenInEditor={onOpenInEditor} />
          </div>
        )}
      </div>
    </div>
  );
}
