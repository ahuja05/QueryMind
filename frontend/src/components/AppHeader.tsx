"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { ThemeToggle } from "@/lib/theme";
import type { User } from "@/lib/types";

export function Logo({ size = "md" }: { size?: "md" | "lg" }) {
  return (
    <span className={size === "lg" ? "font-mono text-lg" : "font-mono text-[15px]"}>
      <span className="text-fg">query</span>
      <span className="text-signal">mind</span>
      <span className="ml-0.5 inline-block h-[1em] w-[0.5em] translate-y-[0.15em] animate-pulse bg-signal/80" />
    </span>
  );
}

export default function AppHeader({ user, onLogout }: { user: User | null; onLogout: () => void }) {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-page/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link href="/dashboard">
          <Logo />
        </Link>
        <div className="flex items-center gap-4 text-sm">
          {user && (
            <>
              <span className="hidden font-mono text-xs text-fg-faint sm:inline">{user.email}</span>
              <button onClick={onLogout} className="flex items-center gap-1.5 text-fg-muted hover:text-fg">
                <LogOut size={14} /> Log out
              </button>
            </>
          )}
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
