"use client";

import { Moon, Sun } from "lucide-react";
import { useSyncExternalStore } from "react";

// The theme lives on <html class="dark">, set before paint by the script in layout.tsx.
// Components read it through this store so they re-render when it flips.
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}

export function useIsDark(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => document.documentElement.classList.contains("dark"),
    () => true,
  );
}

export function setTheme(dark: boolean) {
  document.documentElement.classList.toggle("dark", dark);
  try {
    localStorage.setItem("qm_theme", dark ? "dark" : "light");
  } catch {
    /* storage unavailable: theme still applies for this visit */
  }
}

export function ThemeToggle() {
  const dark = useIsDark();
  return (
    <button
      onClick={() => setTheme(!dark)}
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      title={dark ? "Light theme" : "Dark theme"}
      className="grid h-8 w-8 place-items-center rounded-full border border-line text-fg-muted transition hover:border-fg/20 hover:text-fg"
    >
      {dark ? <Sun size={14} /> : <Moon size={14} />}
    </button>
  );
}
