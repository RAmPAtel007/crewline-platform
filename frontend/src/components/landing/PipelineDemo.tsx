"use client";

import React, { useEffect, useState } from "react";
import { Bot, CheckCircle2, Code2, FlaskConical, FolderTree, Loader2, ShieldCheck, Sparkles } from "lucide-react";

const PROMPT = "Fix divide() in calc.py and raise ValueError when b is 0";

// Literal class strings so Tailwind keeps them.
const STAGES = [
  {
    title: "Indexer",
    desc: "Maps files & symbols",
    meta: "42 files · 318 symbols",
    log: "indexer   › parsed 42 files, resolved 318 symbols",
    icon: FolderTree,
    tone: { icon: "bg-sky-500/15 text-sky-300", ring: "ring-sky-400/50 shadow-sky-500/25", chip: "bg-sky-500/10 text-sky-300" },
  },
  {
    title: "Supervisor",
    desc: "Plans & splits the work",
    meta: "2 sub-agents",
    log: "planner   › split task into 2 parallel work streams",
    icon: Bot,
    tone: { icon: "bg-violet-500/15 text-violet-300", ring: "ring-violet-400/50 shadow-violet-500/25", chip: "bg-violet-500/10 text-violet-300" },
  },
  {
    title: "Coder",
    desc: "Writes a git patch",
    meta: "+18 −4 lines",
    log: "coder     › generated patch for calc.py (+18 −4)",
    icon: Code2,
    tone: { icon: "bg-indigo-500/15 text-indigo-300", ring: "ring-indigo-400/50 shadow-indigo-500/25", chip: "bg-indigo-500/10 text-indigo-300" },
  },
  {
    title: "Risk gate",
    desc: "Asks you if it's risky",
    meta: "Auto-approved",
    log: "review    › no destructive actions found, approved",
    icon: ShieldCheck,
    tone: { icon: "bg-amber-500/15 text-amber-300", ring: "ring-amber-400/50 shadow-amber-500/25", chip: "bg-amber-500/10 text-amber-300" },
  },
  {
    title: "Sandbox tests",
    desc: "Runs your test suite",
    meta: "3/3 passed",
    log: "tester    › pytest: 3 passed in 0.41s",
    icon: FlaskConical,
    tone: { icon: "bg-emerald-500/15 text-emerald-300", ring: "ring-emerald-400/50 shadow-emerald-500/25", chip: "bg-emerald-500/10 text-emerald-300" },
  },
];

export function PipelineDemo() {
  const [typed, setTyped] = useState(0);
  const [stage, setStage] = useState(-1); // -1 = typing, 0..4 = running stage, 5 = done

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setTyped(PROMPT.length);
      setStage(STAGES.length);
      return;
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let t: ReturnType<typeof setTimeout>;
    if (stage === -1) {
      t = typed < PROMPT.length ? setTimeout(() => setTyped((n) => n + 1), 32) : setTimeout(() => setStage(0), 450);
    } else if (stage < STAGES.length) {
      t = setTimeout(() => setStage((s) => s + 1), 1250);
    } else {
      t = setTimeout(() => {
        setTyped(0);
        setStage(-1);
      }, 3200);
    }
    return () => clearTimeout(t);
  }, [typed, stage]);

  const done = stage >= STAGES.length;
  const progress = stage < 0 ? 0 : Math.min(100, (stage / STAGES.length) * 100);
  const logLine = stage < 0 ? "waiting for instructions…" : done ? "✓ turn 1 verified · committed 5ad837b" : STAGES[stage].log;

  return (
    <div className="relative mx-auto max-w-5xl">
      {/* glow behind the window */}
      <div className="absolute -inset-x-8 -inset-y-6 -z-10 rounded-[40px] bg-gradient-to-r from-sky-500/20 via-indigo-500/25 to-fuchsia-500/20 opacity-70 blur-3xl" />

      <div className="overflow-hidden rounded-[22px] border border-white/10 bg-slate-950/80 shadow-2xl shadow-black/50 backdrop-blur-xl">
        {/* window bar */}
        <div className="flex items-center justify-between gap-3 border-b border-white/[0.07] bg-white/[0.02] px-4 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <span className="h-3 w-3 shrink-0 rounded-full bg-rose-500/80" />
            <span className="h-3 w-3 shrink-0 rounded-full bg-amber-400/80" />
            <span className="h-3 w-3 shrink-0 rounded-full bg-emerald-500/80" />
            <span className="ml-2 truncate font-mono text-[11px] text-slate-400">crewline://workspace/math_calculator</span>
          </div>
          <span
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[10.5px] transition-colors duration-500 ${
              done ? "bg-emerald-500/10 text-emerald-300" : stage >= 0 ? "bg-indigo-500/10 text-indigo-300" : "bg-white/5 text-slate-400"
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${done ? "bg-emerald-400" : stage >= 0 ? "animate-pulse bg-indigo-400" : "bg-slate-500"}`} />
            {done ? "Verified" : stage >= 0 ? "Running" : "Idle"}
          </span>
        </div>

        {/* progress */}
        <div className="h-[2px] w-full bg-white/[0.04]">
          <div
            className="h-full bg-gradient-to-r from-sky-400 via-indigo-400 to-emerald-400 transition-[width] duration-700 ease-out-expo"
            style={{ width: `${done ? 100 : progress}%` }}
          />
        </div>

        <div className="space-y-5 p-4 text-left sm:p-6">
          {/* prompt */}
          <div className="flex items-start gap-3 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 sm:p-3.5">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-300">
              <Sparkles className="h-3.5 w-3.5" />
            </span>
            <p className="min-h-[1.5rem] font-mono text-[12.5px] leading-6 text-slate-200 sm:text-[13px]">
              {PROMPT.slice(0, typed)}
              {stage === -1 && <span className="ml-0.5 inline-block h-4 w-[7px] translate-y-0.5 animate-blink bg-indigo-300" />}
            </p>
          </div>

          {/* stages */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-5 sm:gap-3">
            {STAGES.map((s, i) => {
              const status = done || i < stage ? "done" : i === stage ? "active" : "pending";
              const Icon = s.icon;
              return (
                <div
                  key={s.title}
                  className={`relative flex items-center gap-3 rounded-2xl border p-3 transition-all duration-500 ease-out-expo sm:flex-col sm:items-start sm:gap-2.5 sm:p-3.5 ${
                    status === "active"
                      ? `border-white/15 bg-white/[0.06] shadow-lg ring-1 ${s.tone.ring} sm:-translate-y-1`
                      : status === "done"
                        ? "border-white/[0.08] bg-white/[0.03]"
                        : "border-white/[0.05] bg-transparent opacity-45"
                  }`}
                >
                  <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ${s.tone.icon}`}>
                    {status === "active" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Icon className="h-4 w-4" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 text-[13px] font-semibold text-white">
                      {s.title}
                      {status === "done" && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 animate-in zoom-in-50 duration-300" />}
                    </div>
                    <div className="text-[11.5px] text-slate-400">{s.desc}</div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 font-mono text-[10px] transition-opacity duration-500 ${s.tone.chip} ${
                      status === "done" ? "opacity-100" : "opacity-0"
                    }`}
                  >
                    {s.meta}
                  </span>
                </div>
              );
            })}
          </div>

          {/* log line */}
          <div className="flex items-center gap-2 overflow-hidden rounded-xl border border-white/[0.06] bg-black/30 px-3 py-2 font-mono text-[11.5px]">
            <span className="text-slate-500">$</span>
            <span key={logLine} className={`truncate animate-in fade-in slide-in-from-bottom-1 duration-300 ${done ? "text-emerald-300" : "text-slate-300"}`}>
              {logLine}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
