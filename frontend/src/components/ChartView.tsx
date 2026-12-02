"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatNumber } from "@/lib/format";
import { useIsDark } from "@/lib/theme";
import type { Chart, ChartType } from "@/lib/types";

// Signal orange first; each theme gets shades that stay distinguishable on its background.
const PALETTES = {
  dark: ["#ff7a2f", "#2dd4bf", "#60a5fa", "#fbbf24", "#f472b6", "#a3e635", "#a78bfa", "#94a3b8", "#fb7185", "#34d399"],
  light: ["#fa6800", "#0d9488", "#2563eb", "#d97706", "#db2777", "#65a30d", "#7c3aed", "#64748b", "#e11d48", "#059669"],
};

// Recharts sets SVG presentation attributes, which can't read CSS variables, so colours are resolved here.
function chartTheme(dark: boolean) {
  return {
    palette: dark ? PALETTES.dark : PALETTES.light,
    grid: dark ? "rgba(255,255,255,0.05)" : "rgba(15,15,15,0.06)",
    axis: {
      tick: { fontSize: 11, fill: dark ? "#6b6f74" : "#6f7378", fontFamily: "var(--font-dm-mono)" },
      tickLine: false,
      axisLine: { stroke: dark ? "rgba(255,255,255,0.08)" : "rgba(15,15,15,0.1)" },
    },
    cursor: dark ? "rgba(255,255,255,0.04)" : "rgba(15,15,15,0.04)",
    page: dark ? "#050505" : "#ffffff",
  };
}
const tickFmt = (v: unknown) => formatNumber(v, "compact");
const tipFmt = (v: unknown) => formatNumber(v);

/** Build chart rows from a query result's columns/rows. */
export function rowsToData(columns: string[], rows: unknown[][]): Record<string, unknown>[] {
  return rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])));
}

interface Props {
  chart: Chart;
  data?: Record<string, unknown>[];
  type?: ChartType;
  height?: number;
}

export default function ChartView({ chart, data, type, height = 260 }: Props) {
  const t = chartTheme(useIsDark());
  const PALETTE = t.palette;
  const axisProps = t.axis;
  const GRID = t.grid;
  const rows = data ?? chart.data ?? [];
  const kind = type ?? chart.type;
  const x = chart.x ?? "";
  const ys = chart.y ?? [];
  if (!rows.length || !x || !ys.length) return null;

  const shortTick = (v: unknown) => {
    const s = String(v ?? "");
    return s.length > 14 ? s.slice(0, 13) + "…" : s;
  };

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        {kind === "line" ? (
          <LineChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="lineGlow" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor={PALETTE[0]} stopOpacity={0.75} />
                <stop offset="100%" stopColor={PALETTE[0]} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey={x} {...axisProps} tickFormatter={shortTick} minTickGap={16} />
            <YAxis {...axisProps} tickFormatter={tickFmt} width={56} />
            <Tooltip formatter={tipFmt} />
            {ys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
            {ys.map((y, i) => (
              <Line
                key={y}
                type="monotone"
                dataKey={y}
                stroke={i === 0 ? "url(#lineGlow)" : PALETTE[i]}
                strokeWidth={2}
                dot={rows.length < 40 ? { r: 2.5, fill: PALETTE[i], strokeWidth: 0 } : false}
                activeDot={{ r: 4 }}
              />
            ))}
          </LineChart>
        ) : kind === "pie" ? (
          <PieChart>
            <Tooltip formatter={tipFmt} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Pie data={rows} dataKey={ys[0]} nameKey={x} innerRadius="52%" outerRadius="80%" paddingAngle={2} stroke={t.page}>
              {rows.map((_, i) => (
                <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
              ))}
            </Pie>
          </PieChart>
        ) : kind === "scatter" ? (
          <ScatterChart margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
            <CartesianGrid stroke={GRID} />
            <XAxis type="number" dataKey={x} name={chart.xLabel ?? x} {...axisProps} tickFormatter={tickFmt} />
            <YAxis type="number" dataKey={ys[0]} name={chart.yLabel ?? ys[0]} {...axisProps} tickFormatter={tickFmt} width={56} />
            <Tooltip formatter={tipFmt} cursor={{ strokeDasharray: "3 3", stroke: t.axis.tick.fill }} />
            <Scatter data={rows} fill={PALETTE[0]} fillOpacity={0.6} />
          </ScatterChart>
        ) : (
          <BarChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey={x} {...axisProps} tickFormatter={shortTick} interval={rows.length > 12 ? "preserveStartEnd" : 0} />
            <YAxis {...axisProps} tickFormatter={tickFmt} width={56} />
            <Tooltip formatter={tipFmt} cursor={{ fill: t.cursor }} />
            {ys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
            {ys.map((y, i) => (
              <Bar key={y} dataKey={y} fill={PALETTE[i]} radius={[3, 3, 0, 0]} maxBarSize={44} />
            ))}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
