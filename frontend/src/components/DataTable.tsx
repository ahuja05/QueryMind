import { cx, formatCell } from "@/lib/format";

export default function DataTable({
  columns,
  rows,
  maxHeight = 420,
}: {
  columns: string[];
  rows: unknown[][];
  maxHeight?: number;
}) {
  if (!columns.length) return <p className="text-sm text-fg-faint">No columns returned.</p>;
  return (
    <div className="scrollbar-thin overflow-auto rounded-lg border border-line bg-page" style={{ maxHeight }}>
      <table className="min-w-full font-mono text-[13px]">
        <thead className="sticky top-0 z-10 bg-surface">
          <tr>
            {columns.map((c) => (
              <th key={c} className="whitespace-nowrap border-b border-line px-3 py-2 text-left text-[11px] font-medium uppercase tracking-wider text-fg-faint">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="transition-colors hover:bg-fg/[0.03]">
              {r.map((v, j) => (
                <td
                  key={j}
                  className={cx(
                    "whitespace-nowrap border-b border-fg/[0.05] px-3 py-1.5",
                    typeof v === "number" ? "text-right tabular-nums text-fg" : "text-fg-muted",
                    v === null && "italic text-fg-faint",
                  )}
                >
                  {formatCell(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p className="p-4 text-sm text-fg-faint">No rows.</p>}
    </div>
  );
}
