"use client";

import { Check, ChevronRight, Copy, Play } from "lucide-react";
import { useState } from "react";
import { cx } from "@/lib/format";

const KEYWORDS =
  /\b(SELECT|FROM|WHERE|GROUP BY|ORDER BY|HAVING|LIMIT|OFFSET|WITH|AS|AND|OR|NOT|IN|IS|NULL|CASE|WHEN|THEN|ELSE|END|JOIN|LEFT|ON|OVER|PARTITION BY|DESC|ASC|DISTINCT|UNION|ALL|FILTER|WITHIN GROUP|BETWEEN|LIKE|ILIKE|CAST|NULLS LAST)\b/g;

/** Tiny highlighter: keywords, strings, numbers, comments. Good enough for read-only display. */
function highlight(sql: string) {
  return sql.split("\n").map((line, li) => {
    const comment = line.indexOf("--");
    const code = comment >= 0 ? line.slice(0, comment) : line;
    const parts = code.split(/('(?:[^']|'')*')/g).flatMap((part, pi) => {
      if (part.startsWith("'")) return [<span key={`${li}s${pi}`} className="text-emerald-700 dark:text-emerald-300">{part}</span>];
      return part.split(KEYWORDS).map((tok, ti) =>
        ti % 2 === 1 ? (
          <span key={`${li}k${pi}-${ti}`} className="text-signal">{tok}</span>
        ) : (
          <span key={`${li}t${pi}-${ti}`}>{tok}</span>
        ),
      );
    });
    return (
      <div key={li}>
        {parts}
        {comment >= 0 && <span className="text-fg-faint">{line.slice(comment)}</span>}
        {!line && " "}
      </div>
    );
  });
}

export default function SqlBlock({
  sql,
  defaultOpen = false,
  label = "SQL",
  onOpenInEditor,
}: {
  sql: string;
  defaultOpen?: boolean;
  label?: string;
  onOpenInEditor?: (sql: string) => void;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    await navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="overflow-hidden rounded-lg border border-line bg-page">
      <div className="flex items-center justify-between px-3 py-1.5">
        <button onClick={() => setOpen(!open)} className="flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-fg-faint hover:text-fg">
          <ChevronRight size={13} className={cx("transition-transform", open && "rotate-90")} /> {label}
        </button>
        {open && (
          <div className="flex items-center gap-3 font-mono text-[11px] text-fg-faint">
            {onOpenInEditor && (
              <button onClick={() => onOpenInEditor(sql)} className="flex items-center gap-1 hover:text-signal">
                <Play size={11} /> edit
              </button>
            )}
            <button onClick={copy} className="flex items-center gap-1 hover:text-signal">
              {copied ? <Check size={11} /> : <Copy size={11} />} {copied ? "copied" : "copy"}
            </button>
          </div>
        )}
      </div>
      {open && (
        <pre className="scrollbar-thin overflow-x-auto border-t border-line px-4 py-3 font-mono text-xs leading-relaxed text-fg-muted">
          {highlight(sql)}
        </pre>
      )}
    </div>
  );
}
