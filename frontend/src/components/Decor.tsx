"use client";

import dynamic from "next/dynamic";

// Decorative Aceternity effects use Math.random() while rendering, which Next.js can't
// prerender deterministically. They're purely visual, so they render only in the browser.
export const BackgroundBeams = dynamic(() => import("./ui/background-beams").then((m) => m.BackgroundBeams), { ssr: false });

export const BackgroundBeamsWithCollision = dynamic(
  () => import("./ui/background-beams-with-collision").then((m) => m.BackgroundBeamsWithCollision),
  { ssr: false },
);

export const SparklesCore = dynamic(() => import("./ui/sparkles").then((m) => m.SparklesCore), { ssr: false });
