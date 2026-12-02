"use client";

import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/AppHeader";
import { BackgroundBeamsWithCollision, SparklesCore } from "@/components/Decor";
import { BentoGrid, BentoGridItem } from "@/components/ui/bento-grid";
import { DottedGlowBackground } from "@/components/ui/dotted-glow-background";
import { Button as MovingBorderButton } from "@/components/ui/moving-border";
import { TextGenerateEffect } from "@/components/ui/text-generate-effect";
import { ThemeToggle } from "@/lib/theme";

const card = "border-line bg-surface dark:border-line dark:bg-surface";

/* ---------- small static visuals used inside the bento cards ---------- */

function TypeChips() {
  const cols = [
    ["order_date", "DATE"],
    ["revenue", "DOUBLE"],
    ["returned", "BOOLEAN"],
    ["city", "TEXT"],
    ["zip", "TEXT · keeps 0s"],
    ["quantity", "BIGINT"],
    ["discount_pct", "BIGINT"],
    ["rating", "BIGINT · 12% null"],
  ];
  return (
    <div className="flex flex-1 flex-wrap content-center gap-2 rounded-lg border border-dashed border-line bg-page p-4 font-mono text-[11px]">
      {cols.map(([name, type]) => (
        <span key={name} className="rounded-full border border-line bg-surface px-2.5 py-1 text-fg-muted">
          {name} <span className="text-signal">{type}</span>
        </span>
      ))}
    </div>
  );
}

function MiniBars() {
  const bars = [38, 52, 44, 61, 30, 74, 96, 82, 58, 47];
  return (
    <div className="flex flex-1 items-end gap-1.5 rounded-lg border border-dashed border-line bg-page p-4">
      {bars.map((h, i) => (
        <div key={i} className="flex-1 rounded-t-sm bg-signal/75 transition-all group-hover/bento:bg-signal" style={{ height: `${h}%` }} />
      ))}
    </div>
  );
}

function ChatToSql() {
  return (
    <div className="flex flex-1 flex-col justify-center gap-2 rounded-lg border border-dashed border-line bg-page p-4 text-xs">
      <span className="self-end rounded-lg rounded-br-sm bg-signal px-3 py-1.5 text-on-signal">now only for Mumbai</span>
      <span className="font-mono text-[11px] text-fg-faint">
        … <span className="text-signal">WHERE</span> city = <span className="text-emerald-700 dark:text-emerald-300">&apos;Mumbai&apos;</span>
      </span>
    </div>
  );
}

function GuardLog() {
  const lines: [string, boolean, string][] = [
    ["SELECT city, SUM(revenue) …", true, "ok · 7 rows · 41ms"],
    ["DELETE FROM sales", false, "blocked · only SELECT allowed"],
    ["SELECT * FROM public.users", false, "blocked · not your table"],
    ["SELECT pg_sleep(60)", false, "blocked · function not allowed"],
  ];
  return (
    <div className="flex-1 space-y-1.5 rounded-lg border border-dashed border-line bg-page p-4 font-mono text-[11px]">
      {lines.map(([sql, ok, note]) => (
        <div key={sql} className="flex items-center justify-between gap-3">
          <span className="truncate text-fg-muted">{sql}</span>
          <span className={ok ? "shrink-0 text-emerald-600 dark:text-emerald-400" : "shrink-0 text-red-600 dark:text-red-400"}>{note}</span>
        </div>
      ))}
    </div>
  );
}

/* ---------- hero preview: what a real answer looks like ---------- */

function ProductPreview() {
  // Real figures from sample_data/ecommerce_orders.csv (bar width relative to the top category).
  const rows = [
    ["Electronics", 21.1, 100],
    ["Fashion", 3.7, 17.5],
    ["Home & Kitchen", 2.0, 9.5],
    ["Beauty", 0.6, 2.8],
    ["Books", 0.4, 1.9],
  ] as const;
  return (
    <div className="relative mx-auto mt-16 w-full max-w-4xl">
      <span className="pointer-events-none absolute -left-40 top-36 hidden -rotate-6 font-hand text-2xl leading-tight text-signal xl:block">
        the actual SQL
        <br />
        it ran →
      </span>
      <span className="pointer-events-none absolute -right-36 bottom-20 hidden rotate-3 font-hand text-2xl leading-tight text-signal xl:block">
        ← numbers from
        <br />
        Postgres, not the AI
      </span>
      <div className="rounded-2xl border border-line bg-surface p-1.5 shadow-[0_30px_80px_-30px_rgba(250,104,0,0.35)]">
        <div className="rounded-xl border border-line bg-page">
          <div className="flex items-center gap-1.5 border-b border-line px-4 py-2.5">
            <span className="h-2.5 w-2.5 rounded-full bg-fg/10" />
            <span className="h-2.5 w-2.5 rounded-full bg-fg/10" />
            <span className="h-2.5 w-2.5 rounded-full bg-fg/10" />
            <span className="ml-3 font-mono text-[11px] text-fg-faint">ecommerce_orders · 3,191 rows</span>
          </div>
          <div className="grid gap-6 p-5 text-left md:grid-cols-[1.1fr_1fr]">
            <div className="space-y-4">
              <div className="ml-auto w-fit rounded-xl rounded-br-sm bg-signal px-3.5 py-2 text-sm text-on-signal">Which category drives our revenue?</div>
              <pre className="overflow-x-auto rounded-lg border border-line bg-surface p-3 font-mono text-[11.5px] leading-relaxed text-fg-muted">
                <span className="text-signal">SELECT</span> category,{"\n"}
                {"  "}
                <span className="text-signal">ROUND</span>(SUM(revenue) / 1e6, 1) <span className="text-signal">AS</span> revenue_m{"\n"}
                <span className="text-signal">FROM</span> ecommerce_orders{"\n"}
                <span className="text-signal">GROUP BY</span> category{"\n"}
                <span className="text-signal">ORDER BY</span> revenue_m <span className="text-signal">DESC</span>;
              </pre>
              <p className="text-sm leading-relaxed text-fg-muted">
                <span className="text-fg">Electronics</span> brings in 21.1M, about <span className="text-fg">76% of all revenue</span>, almost six times
                Fashion in second place.
              </p>
            </div>
            <div className="space-y-2.5 self-center">
              {rows.map(([name, value, pct]) => (
                <div key={name} className="grid grid-cols-[96px_1fr_40px] items-center gap-3 font-mono text-[11px]">
                  <span className="truncate text-fg-muted">{name}</span>
                  <div className="h-5 rounded-sm bg-fg/[0.05]">
                    <div className="h-5 rounded-sm bg-gradient-to-r from-signal/70 to-signal" style={{ width: `${pct}%` }} />
                  </div>
                  <span className="text-right tabular-nums text-fg">{value.toFixed(1)}M</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Home() {
  return (
    <main className="flex-1 overflow-x-hidden">
      <section className="relative overflow-hidden">
        <DottedGlowBackground
          className="pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_75%_55%_at_50%_10%,black,transparent)]"
          gap={14}
          radius={1.4}
          color="rgba(15,15,15,0.28)"
          darkColor="rgba(255,255,255,0.22)"
          glowColor="rgba(250,104,0,0.9)"
          darkGlowColor="rgba(255,122,47,0.95)"
          opacity={0.9}
          speedMin={0.3}
          speedMax={1.1}
        />

        <nav className="relative z-10 mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-4 text-sm">
            <Link href="/login" className="text-fg-muted hover:text-fg">
              Sign in
            </Link>
            <Link href="/register" className="rounded-full bg-fg px-4 py-1.5 font-medium text-page hover:opacity-90">
              Get started
            </Link>
            <ThemeToggle />
          </div>
        </nav>

        <div className="relative z-10 mx-auto max-w-5xl px-4 pb-24 pt-20 text-center sm:pt-28">
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">
            No. 01 · csv / xlsx <span className="text-signal">→</span> postgresql <span className="text-signal">→</span> answers
          </p>
          <h1 className="mx-auto mt-6 max-w-4xl text-5xl font-medium tracking-[-0.035em] text-fg sm:text-7xl">
            Ask your spreadsheet
            <span className="relative mx-auto mt-1 block w-fit">
              <span className="font-serif text-6xl font-normal italic text-signal sm:text-8xl">anything.</span>
              <span className="absolute -bottom-3 left-[10%] h-px w-[80%] bg-gradient-to-r from-transparent via-signal to-transparent" />
              <span className="absolute -bottom-3 left-[30%] h-[3px] w-[40%] bg-gradient-to-r from-transparent via-signal to-transparent blur-sm" />
              <SparklesCore
                className="absolute -bottom-20 left-0 h-20 w-full [mask-image:radial-gradient(180px_60px_at_top,white,transparent)]"
                background="transparent"
                minSize={0.4}
                maxSize={1.1}
                particleDensity={900}
                particleColor="#fa6800"
              />
            </span>
          </h1>
          <TextGenerateEffect
            words="Drop in a file. QueryMind loads it into a real SQL database, finds the patterns, and answers in plain English, with the query behind every number."
            className="mx-auto mt-10 max-w-2xl font-normal"
            textClassName="text-base leading-relaxed tracking-normal text-fg-muted dark:text-fg-muted sm:text-lg"
            duration={0.4}
          />
          <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
            <MovingBorderButton
              as={Link}
              href="/register"
              borderRadius="9999px"
              duration={3500}
              containerClassName="h-12 w-52"
              borderClassName="bg-[radial-gradient(var(--signal)_40%,transparent_60%)]"
              className="gap-2 border-line bg-surface/90 text-sm font-medium text-fg"
            >
              Start analysing <ArrowRight size={15} />
            </MovingBorderButton>
            <Link href="/login" className="font-mono text-xs uppercase tracking-wider text-fg-faint hover:text-fg">
              I have an account
            </Link>
          </div>

          <ProductPreview />
        </div>
      </section>

      <section className="border-t border-dashed border-line">
        <div className="mx-auto max-w-6xl px-4 py-24 sm:px-6">
          <div className="mb-12 flex flex-wrap items-end justify-between gap-6">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">No. 02 · how it works</p>
              <h2 className="mt-3 max-w-lg text-3xl font-medium tracking-tight text-fg sm:text-4xl">
                Numbers come from <span className="font-serif font-normal italic text-signal">SQL</span>. Words come from the model.
              </h2>
            </div>
            <p className="max-w-sm text-sm leading-relaxed text-fg-faint">
              Every insight and answer is computed by a query you can open and run. The language model only explains results it has been given, so it
              never invents figures.
            </p>
          </div>
          <BentoGrid className="md:auto-rows-[17rem]">
            <BentoGridItem
              className={`${card} md:col-span-2`}
              header={<TypeChips />}
              title={<span className="text-fg">Spreadsheet → typed SQL table</span>}
              description={<span className="text-fg-faint">Dates, currency, booleans and codes with leading zeros are detected, then bulk-loaded with COPY.</span>}
            />
            <BentoGridItem
              className={card}
              header={<MiniBars />}
              title={<span className="text-fg">Insights, unprompted</span>}
              description={<span className="text-fg-faint">Trends, top categories, rates, outliers and correlations, found on upload.</span>}
            />
            <BentoGridItem
              className={card}
              header={<ChatToSql />}
              title={<span className="text-fg">Conversational follow-ups</span>}
              description={<span className="text-fg-faint">Context carries over, and failed SQL is repaired automatically.</span>}
            />
            <BentoGridItem
              className={`${card} md:col-span-2`}
              header={<GuardLog />}
              title={
                <span className="flex items-center gap-2 text-fg">
                  <ShieldCheck size={16} className="text-signal" /> Read-only by construction
                </span>
              }
              description={<span className="text-fg-faint">AST validation, READ ONLY transactions, timeouts and per-user schemas.</span>}
            />
          </BentoGrid>
        </div>
      </section>

      <BackgroundBeamsWithCollision className="h-[26rem] border-t border-dashed border-line md:h-[30rem]">
        <div className="relative z-20 px-4 text-center">
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-fg-faint">No. 03 · your turn</p>
          <h2 className="mt-4 text-4xl font-medium tracking-tight text-fg sm:text-6xl">
            Your data already <span className="font-serif font-normal italic text-signal">knows.</span>
          </h2>
          <p className="mx-auto mt-4 max-w-md text-fg-muted">Upload a spreadsheet and ask it something. It takes about ten seconds.</p>
          <Link
            href="/register"
            className="mt-8 inline-flex items-center gap-2 rounded-full bg-signal px-6 py-3 text-sm font-medium text-on-signal transition hover:bg-signal-soft"
          >
            Start analysing <ArrowRight size={15} />
          </Link>
          <p className="mt-5 rotate-[-2deg] font-hand text-xl text-fg-faint">no credit card, just a CSV</p>
        </div>
      </BackgroundBeamsWithCollision>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-8 font-mono text-[11px] text-fg-faint sm:px-6">
          <Logo />
          <span>Next.js · FastAPI · PostgreSQL · sqlglot · Gemini / Claude / Groq</span>
        </div>
      </footer>
    </main>
  );
}
