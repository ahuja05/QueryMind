"use client";

import { AlertCircle, ArrowUpRight, Loader2, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import AppHeader from "@/components/AppHeader";
import { Card } from "@/components/ui/card-hover-effect";
import { FileUpload } from "@/components/ui/file-upload";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cx, timeAgo } from "@/lib/format";
import type { DatasetSummary, Health, Stats } from "@/lib/types";

const PIPELINE = ["parse file", "infer types", "COPY → postgres", "profile columns", "compute insights"];

export default function Dashboard() {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const [datasets, setDatasets] = useState<DatasetSummary[] | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [uploaderKey, setUploaderKey] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);

  const load = useCallback(() => {
    api.listDatasets().then(setDatasets).catch((e) => setError(e.message));
    api.stats().then(setStats).catch(() => {});
  }, []);

  useEffect(() => {
    if (!user) return;
    load();
    api.health().then(setHealth).catch(() => {});
  }, [user, load]);

  const upload = async (files: File[]) => {
    const file = files[0];
    if (!file || uploading) return;
    setError("");
    setUploading(file.name);
    try {
      const ds = await api.upload(file);
      router.push(`/datasets/${ds.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
      setUploading(null);
      setUploaderKey((k) => k + 1); // reset the drop zone
    }
  };

  const remove = async (e: React.MouseEvent, id: number) => {
    e.preventDefault();
    if (!confirm("Delete this dataset and its SQL table?")) return;
    await api.deleteDataset(id);
    load();
  };

  if (loading || !user) {
    return (
      <div className="grid flex-1 place-items-center text-fg-faint">
        <Loader2 className="animate-spin" />
      </div>
    );
  }

  return (
    <>
      <AppHeader user={user} onLogout={logout} />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">workspace</p>
            <h1 className="mt-2 text-3xl font-medium tracking-tight text-fg">
              Your <span className="font-serif italic">datasets</span>
            </h1>
          </div>
          {health && (
            <div className="flex gap-4 font-mono text-[11px] uppercase tracking-wider">
              <StatusDot ok={health.database} label="postgres" />
              <StatusDot ok={health.llm.configured} label={`${health.llm.provider} · ${health.llm.model}`} />
            </div>
          )}
        </div>

        <div className="relative mt-8 overflow-hidden rounded-2xl border border-dashed border-fg/15 bg-surface/50">
          <FileUpload key={uploaderKey} onChange={upload} />
          <AnimatePresence>
            {uploading && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="absolute inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-page/90 backdrop-blur-sm"
              >
                <p className="text-fg">
                  Analysing <span className="font-mono text-signal">{uploading}</span>
                </p>
                <div className="flex flex-wrap justify-center gap-2 font-mono text-[11px] text-fg-faint">
                  {PIPELINE.map((step, i) => (
                    <motion.span
                      key={step}
                      initial={{ opacity: 0.3 }}
                      animate={{ opacity: [0.3, 1, 0.3] }}
                      transition={{ duration: 1.6, repeat: Infinity, delay: i * 0.3 }}
                      className="rounded border border-line px-2 py-1"
                    >
                      {step}
                    </motion.span>
                  ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <p className="mt-2 font-mono text-[11px] text-fg-faint">.csv · .tsv · .xlsx, up to 25 MB, one table per file</p>
        {error && (
          <p className="mt-3 flex items-center gap-2 rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">
            <AlertCircle size={15} /> {error}
          </p>
        )}

        {stats && stats.nl_queries > 0 && (
          <div className="mt-10 grid grid-cols-2 divide-line overflow-hidden rounded-xl border border-line sm:grid-cols-4 sm:divide-x">
            <Stat label="questions asked" value={stats.nl_queries.toLocaleString()} />
            <Stat label="answered" value={stats.nl_success_rate != null ? `${stats.nl_success_rate}%` : "–"} />
            <Stat label="avg sql attempts" value={stats.avg_attempts?.toFixed(2) ?? "–"} />
            <Stat label="avg response" value={stats.avg_latency_ms != null ? `${(stats.avg_latency_ms / 1000).toFixed(1)}s` : "–"} />
          </div>
        )}

        <div className="mt-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3">
          {datasets?.map((ds, idx) => (
            <Link
              key={ds.id}
              href={`/datasets/${ds.id}`}
              className="group relative block h-full w-full p-2"
              onMouseEnter={() => setHovered(idx)}
              onMouseLeave={() => setHovered(null)}
            >
              <AnimatePresence>
                {hovered === idx && (
                  <motion.span
                    className="absolute inset-0 block h-full w-full rounded-3xl bg-fg/[0.05]"
                    layoutId="datasetHover"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1, transition: { duration: 0.15 } }}
                    exit={{ opacity: 0, transition: { duration: 0.15, delay: 0.2 } }}
                  />
                )}
              </AnimatePresence>
              <Card className="border-line bg-surface group-hover:border-fg/15">
                <div className="flex items-start justify-between">
                  <span className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">
                    {String(idx + 1).padStart(2, "0")} · {timeAgo(ds.created_at)}
                  </span>
                  <span className="flex items-center gap-1">
                    <button
                      onClick={(e) => remove(e, ds.id)}
                      className="rounded-md p-1.5 text-fg-faint opacity-0 transition hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                      title="Delete"
                    >
                      <Trash2 size={14} />
                    </button>
                    <ArrowUpRight size={16} className="text-fg-faint transition group-hover:text-signal" />
                  </span>
                </div>
                <h3 className="mt-6 truncate text-lg font-medium tracking-tight text-fg">{ds.name}</h3>
                <p className="mt-1 truncate font-mono text-xs text-fg-faint">
                  {ds.original_filename} <span className="text-signal">→</span> {ds.table_name}
                </p>
                <div className="mt-6 flex gap-6 font-mono text-xs">
                  <span>
                    <span className="text-fg">{ds.row_count.toLocaleString()}</span> <span className="text-fg-faint">rows</span>
                  </span>
                  <span>
                    <span className="text-fg">{ds.column_count}</span> <span className="text-fg-faint">columns</span>
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
        {datasets?.length === 0 && !uploading && (
          <p className="mt-6 text-center text-sm text-fg-faint">
            Nothing here yet. Try <span className="font-mono text-fg-muted">sample_data/ecommerce_orders.csv</span> from the repo.
          </p>
        )}
      </main>
    </>
  );
}

function StatusDot({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className="flex items-center gap-2 text-fg-faint">
      <span className={cx("h-1.5 w-1.5 rounded-full", ok ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-amber-400")} />
      {label}
      {!ok && " · not configured"}
    </span>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-surface px-5 py-4">
      <div className="font-mono text-[11px] uppercase tracking-wider text-fg-faint">{label}</div>
      <div className="mt-1 font-mono text-2xl tabular-nums text-fg">{value}</div>
    </div>
  );
}
