"use client";

import React, { useEffect, useRef, useState } from "react";

const LINES: { t: string; tone: string; text: string }[] = [
  { t: "00:00.4", tone: "text-sky-300", text: "indexer    parsed 42 files · 318 symbols" },
  { t: "00:01.6", tone: "text-violet-300", text: "supervisor plan: 2 streams (core logic, tests)" },
  { t: "00:02.1", tone: "text-indigo-300", text: "coder      patch calc.py  +18 −4" },
  { t: "00:02.3", tone: "text-amber-300", text: "risk-gate  scan clean · no approval needed" },
  { t: "00:03.9", tone: "text-emerald-300", text: "sandbox    pytest  3 passed in 0.41s" },
  { t: "00:04.0", tone: "text-slate-300", text: "git        commit 5ad837b  \"Crewline: fix divide\"" },
  { t: "00:04.0", tone: "text-emerald-300", text: "✓ turn verified" },
];

/** Agent log that streams in line by line when it scrolls into view, then loops. */
export function LiveLog() {
  const ref = useRef<HTMLDivElement>(null);
  const [count, setCount] = useState(0);
  const [started, setStarted] = useState(false);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setCount(LINES.length);
      return;
    }
    const observer = new IntersectionObserver(([e]) => e.isIntersecting && setStarted(true), { threshold: 0.3 });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!started) return;
    const t = setTimeout(() => setCount((c) => (c >= LINES.length ? 0 : c + 1)), count >= LINES.length ? 3500 : 700);
    return () => clearTimeout(t);
  }, [started, count]);

  return (
    <div ref={ref} className="overflow-hidden rounded-3xl border border-white/10 bg-slate-950/80 shadow-2xl shadow-black/40">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-4 py-3">
        <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-slate-400">agent log · turn 1</span>
        <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-emerald-300">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping-slow rounded-full bg-emerald-400 opacity-60" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
          </span>
          live
        </span>
      </div>
      <div className="min-h-[248px] space-y-1.5 p-4 font-mono text-[12px] leading-relaxed sm:text-[12.5px]">
        {LINES.slice(0, count).map((l, i) => (
          <div key={`${i}-${l.text}`} className="flex gap-3 animate-in fade-in slide-in-from-left-2 duration-300">
            <span className="shrink-0 text-slate-600">{l.t}</span>
            <span className={`min-w-0 whitespace-pre-wrap break-words ${l.tone}`}>{l.text}</span>
          </div>
        ))}
        {count < LINES.length && <span className="inline-block h-4 w-2 animate-blink bg-slate-400/70" />}
      </div>
    </div>
  );
}
