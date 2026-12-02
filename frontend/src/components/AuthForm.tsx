"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "./AppHeader";
import { BackgroundBeams } from "./Decor";
import { api, setToken } from "@/lib/api";
import { ThemeToggle } from "@/lib/theme";

const inputCls =
  "mt-1.5 w-full rounded-lg border border-fg/10 bg-fg/[0.03] px-3 py-2.5 text-sm text-fg outline-none transition placeholder:text-fg-faint focus:border-signal/60 focus:bg-fg/[0.05]";

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = isLogin ? await api.login(email, password) : await api.register(email, password);
      setToken(res.token);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setBusy(false);
    }
  };

  return (
    <main className="relative grid min-h-screen place-items-center overflow-hidden px-4">
      <BackgroundBeams />
      <div className="absolute right-4 top-4 z-20 sm:right-6 sm:top-5">
        <ThemeToggle />
      </div>
      <div className="relative z-10 w-full max-w-sm">
        <Link href="/" className="mb-10 flex justify-center">
          <Logo size="lg" />
        </Link>
        <form onSubmit={submit} className="space-y-5 rounded-2xl border border-line bg-surface/80 p-7 backdrop-blur-xl">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-wider text-signal">{isLogin ? "Sign in" : "New account"}</p>
            <h1 className="mt-2 text-2xl tracking-tight text-fg">
              {isLogin ? (
                <>
                  Welcome <span className="font-serif italic">back</span>
                </>
              ) : (
                <>
                  Start asking <span className="font-serif italic">your data</span>
                </>
              )}
            </h1>
          </div>
          <label className="block text-sm">
            <span className="text-fg-muted">Email</span>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className={inputCls} />
          </label>
          <label className="block text-sm">
            <span className="text-fg-muted">Password</span>
            <input
              type="password"
              required
              minLength={isLogin ? undefined : 8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isLogin ? "••••••••" : "At least 8 characters"}
              className={inputCls}
            />
          </label>
          {error && <p className="rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">{error}</p>}
          <button
            disabled={busy}
            className="group flex w-full items-center justify-center gap-2 rounded-lg bg-signal py-2.5 text-sm font-medium text-on-signal transition hover:bg-signal-soft disabled:opacity-60"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : isLogin ? "Sign in" : "Create account"}
            {!busy && <ArrowRight size={15} className="transition group-hover:translate-x-0.5" />}
          </button>
          <p className="text-center text-sm text-fg-faint">
            {isLogin ? "No account yet? " : "Already registered? "}
            <Link href={isLogin ? "/register" : "/login"} className="text-fg underline-offset-4 hover:underline">
              {isLogin ? "Create one" : "Sign in"}
            </Link>
          </p>
        </form>
      </div>
    </main>
  );
}
