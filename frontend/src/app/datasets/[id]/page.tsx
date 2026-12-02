"use client";

import { Loader2 } from "lucide-react";
import { motion } from "motion/react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import AppHeader from "@/components/AppHeader";
import AskTab from "@/components/dataset/AskTab";
import DataTab from "@/components/dataset/DataTab";
import HistoryTab from "@/components/dataset/HistoryTab";
import InsightsTab from "@/components/dataset/InsightsTab";
import ProfileTab from "@/components/dataset/ProfileTab";
import SqlTab from "@/components/dataset/SqlTab";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cx } from "@/lib/format";
import type { DatasetDetail } from "@/lib/types";

const TABS = [
  { id: "insights", label: "Insights" },
  { id: "ask", label: "Ask" },
  { id: "sql", label: "SQL" },
  { id: "profile", label: "Profile" },
  { id: "data", label: "Data" },
  { id: "history", label: "History" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export default function DatasetPage() {
  // The route param is only known at request time, so it streams in under Suspense.
  return (
    <Suspense
      fallback={
        <div className="grid flex-1 place-items-center text-fg-faint">
          <Loader2 className="animate-spin" />
        </div>
      }
    >
      <DatasetView />
    </Suspense>
  );
}

function DatasetView() {
  const { id } = useParams<{ id: string }>();
  const datasetId = Number(id);
  const { user, logout } = useAuth();
  const [dataset, setDataset] = useState<DatasetDetail | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<TabId>("insights");
  const [sql, setSql] = useState("");

  useEffect(() => {
    if (!user) return;
    api
      .getDataset(datasetId)
      .then((d) => {
        setDataset(d);
        setSql(`SELECT *\nFROM ${d.table_name}\nLIMIT 50;`);
      })
      .catch((e) => setError(e.message));
  }, [user, datasetId]);

  const openInEditor = (s: string) => {
    setSql(s);
    setTab("sql");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <>
      <AppHeader user={user} onLogout={logout} />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">
        <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">
          <Link href="/dashboard" className="hover:text-fg">
            datasets
          </Link>{" "}
          / <span className="text-fg-muted">{dataset?.table_name ?? "…"}</span>
        </p>

        {error && <p className="mt-6 rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">{error}</p>}
        {!dataset && !error && (
          <div className="grid h-64 place-items-center text-fg-faint">
            <Loader2 className="animate-spin" />
          </div>
        )}

        {dataset && (
          <>
            <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
              <h1 className="text-3xl font-medium tracking-tight text-fg sm:text-4xl">{dataset.name}</h1>
              <div className="flex gap-5 font-mono text-xs">
                <Meta value={dataset.row_count.toLocaleString()} label="rows" />
                <Meta value={String(dataset.column_count)} label="columns" />
                <Meta value={dataset.profile ? `${dataset.profile.duplicate_rows}` : "–"} label="duplicates" />
              </div>
            </div>

            <nav className="scrollbar-thin mt-8 flex gap-1 overflow-x-auto border-b border-line">
              {TABS.map(({ id: t, label }, i) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={cx(
                    "relative shrink-0 px-4 pb-3 pt-1 text-sm transition-colors",
                    tab === t ? "text-fg" : "text-fg-faint hover:text-fg-muted",
                  )}
                >
                  <span className="mr-1.5 font-mono text-[10px] text-fg-faint">{String(i + 1).padStart(2, "0")}</span>
                  {label}
                  {tab === t && (
                    <motion.span layoutId="tab-underline" className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-signal" transition={{ type: "spring", stiffness: 500, damping: 40 }} />
                  )}
                </button>
              ))}
            </nav>

            <div className="py-8">
              {tab === "insights" && <InsightsTab dataset={dataset} onUpdate={setDataset} onOpenInEditor={openInEditor} />}
              {/* Ask tab stays mounted so the conversation survives tab switches. */}
              <div className={tab === "ask" ? "" : "hidden"}>
                <AskTab dataset={dataset} onOpenInEditor={openInEditor} />
              </div>
              {tab === "sql" && <SqlTab dataset={dataset} sql={sql} onSqlChange={setSql} />}
              {tab === "profile" && <ProfileTab dataset={dataset} />}
              {tab === "data" && <DataTab dataset={dataset} />}
              {tab === "history" && <HistoryTab datasetId={dataset.id} onOpenInEditor={openInEditor} />}
            </div>
          </>
        )}
      </main>
    </>
  );
}

function Meta({ value, label }: { value: string; label: string }) {
  return (
    <span>
      <span className="text-fg">{value}</span> <span className="text-fg-faint">{label}</span>
    </span>
  );
}
