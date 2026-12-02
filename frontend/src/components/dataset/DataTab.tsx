"use client";

import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import DataTable from "../DataTable";
import { api } from "@/lib/api";
import type { DatasetDetail, RowsResult } from "@/lib/types";

const PAGE = 100;

export default function DataTab({ dataset }: { dataset: DatasetDetail }) {
  const [page, setPage] = useState(0);
  const [data, setData] = useState<RowsResult | null>(null);
  const [loadedPage, setLoadedPage] = useState(-1);
  const loading = loadedPage !== page;
  const pages = Math.max(1, Math.ceil(dataset.row_count / PAGE));

  useEffect(() => {
    let cancelled = false;
    api
      .rows(dataset.id, PAGE, page * PAGE)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setLoadedPage(page);
      })
      .catch(() => !cancelled && setLoadedPage(page));
    return () => {
      cancelled = true;
    };
  }, [dataset.id, page]);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between font-mono text-xs text-fg-faint">
        <span>
          Rows {(page * PAGE + 1).toLocaleString()}–{Math.min((page + 1) * PAGE, dataset.row_count).toLocaleString()} of{" "}
          {dataset.row_count.toLocaleString()}
        </span>
        <div className="flex items-center gap-2">
          {loading && <Loader2 size={14} className="animate-spin" />}
          <button disabled={page === 0} onClick={() => setPage(page - 1)} className="rounded-md border border-line p-1 text-fg-muted hover:border-fg/20 disabled:opacity-30">
            <ChevronLeft size={16} />
          </button>
          <span>
            {page + 1} / {pages}
          </span>
          <button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} className="rounded-md border border-line p-1 text-fg-muted hover:border-fg/20 disabled:opacity-30">
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
      {data && <DataTable columns={data.columns} rows={data.rows} maxHeight={600} />}
    </div>
  );
}
