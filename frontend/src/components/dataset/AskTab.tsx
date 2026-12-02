"use client";

import { Loader2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import ResultPanel from "../ResultPanel";
import { PlaceholdersAndVanishInput } from "../ui/placeholders-and-vanish-input";
import { api } from "@/lib/api";
import type { DatasetDetail, QueryResult } from "@/lib/types";

function suggestions(ds: DatasetDetail): string[] {
  const cols = ds.profile?.columns ?? [];
  const label = (n: string) => n.replace(/_/g, " ");
  const measure =
    cols.find((c) => c.role === "measure" && /revenue|sales|amount|total|profit/.test(c.name)) ?? cols.find((c) => c.role === "measure");
  const cats = cols.filter((c) => c.role === "category");
  const date = cols.find((c) => c.role === "date");
  const flag = cols.find((c) => c.role === "boolean");
  const out: string[] = [];
  if (measure && cats[0]) out.push(`What is the total ${label(measure.name)} by ${label(cats[0].name)}?`);
  if (measure && date) out.push(`Show the monthly trend of ${label(measure.name)}`);
  if (measure && cats[1]) out.push(`Top 5 ${label(cats[1].name)} by average ${label(measure.name)}`);
  if (flag && cats[1]) out.push(`Which ${label(cats[1].name)} has the highest ${label(flag.name)} rate?`);
  out.push("How many rows are there in total?");
  return out.slice(0, 4);
}

interface Turn {
  question: string;
  result?: QueryResult;
  error?: string;
}

export default function AskTab({ dataset, onOpenInEditor }: { dataset: DatasetDetail; onOpenInEditor: (sql: string) => void }) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const ideas = useMemo(() => suggestions(dataset), [dataset]);

  useEffect(() => {
    if (turns.length) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  const ask = async (q: string) => {
    const text = q.trim();
    if (!text || busy) return;
    setQuestion("");
    setBusy(true);
    setTurns((t) => [...t, { question: text }]);
    try {
      const result = await api.ask(dataset.id, text);
      setTurns((t) => t.map((turn, i) => (i === t.length - 1 ? { ...turn, result } : turn)));
    } catch (e) {
      const error = e instanceof Error ? e.message : "Request failed.";
      setTurns((t) => t.map((turn, i) => (i === t.length - 1 ? { ...turn, error } : turn)));
    } finally {
      setBusy(false);
    }
  };

  const placeholders = turns.length
    ? ["Ask a follow-up…", "now only for the last 6 months", "break that down by category", "show it as a percentage"]
    : ideas;

  return (
    <div className="mx-auto max-w-4xl">
      {turns.length === 0 && (
        <div className="py-10 text-center">
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">natural language → sql</p>
          <h2 className="mt-3 text-3xl font-medium tracking-tight text-fg">
            Ask <span className="font-serif italic text-signal">anything</span> about {dataset.name}
          </h2>
          <p className="mx-auto mt-3 max-w-lg text-sm text-fg-faint">
            Your question becomes a read-only SQL query. If the first attempt fails, the error goes back to the model and it repairs the query.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-2">
            {ideas.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                className="rounded-full border border-line px-3.5 py-1.5 text-sm text-fg-muted transition hover:border-signal/40 hover:text-fg"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-8">
        {turns.map((turn, i) => (
          <div key={i} className="space-y-3">
            <div className="flex justify-end">
              <p className="max-w-[80%] rounded-2xl rounded-br-sm bg-signal px-4 py-2 text-sm text-on-signal">{turn.question}</p>
            </div>
            {turn.result ? (
              <ResultPanel result={turn.result} onOpenInEditor={onOpenInEditor} />
            ) : turn.error ? (
              <p className="rounded-xl border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">{turn.error}</p>
            ) : (
              <p className="flex items-center gap-2 font-mono text-xs text-fg-faint">
                <Loader2 size={13} className="animate-spin text-signal" /> writing sql · validating · running
              </p>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <div className="sticky bottom-4 mt-10">
        <PlaceholdersAndVanishInput
          placeholders={placeholders}
          onChange={(e) => setQuestion(e.target.value)}
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
        />
      </div>
    </div>
  );
}
