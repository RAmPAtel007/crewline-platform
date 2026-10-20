"use client";

import { Activity, Cpu, Plus, Sparkles, Terminal, Github } from "lucide-react";

interface NavbarProps {
  onOpenNewTask: () => void;
  onOpenGitModal?: () => void;
  totalRuns: number;
}

export function Navbar({ onOpenNewTask, onOpenGitModal, totalRuns }: NavbarProps) {
  return (
    <header className="h-16 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur-md px-6 flex items-center justify-between sticky top-0 z-40">
      {/* Brand & Logo */}
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center shadow-lg shadow-blue-500/20 ring-1 ring-white/20">
          <Terminal className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-bold tracking-tight text-white flex items-center gap-1.5">
              Crewline
              <span className="text-[10px] uppercase font-mono tracking-widest px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20">
                Autonomous SWE
              </span>
            </h1>
          </div>
          <p className="text-xs text-slate-400 font-mono">Multi-Agent Engine &bull; Gemini 2.0 &bull; Convex Real-Time</p>
        </div>
      </div>

      {/* System Status Indicators & Action */}
      <div className="flex items-center gap-3">
        {/* Convex Live Indicator */}
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-400 font-mono">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          Convex Live Sync
        </div>

        {/* Total Runs Badge */}
        <div className="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 font-mono">
          <Activity className="w-3.5 h-3.5 text-blue-400" />
          <span>{totalRuns} Total Run{totalRuns === 1 ? "" : "s"}</span>
        </div>

        {/* Git Remote / GitHub Sync Button */}
        {onOpenGitModal && (
          <button
            onClick={onOpenGitModal}
            id="btn-git-manager"
            className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-slate-200 text-xs font-semibold shadow-sm transition-all cursor-pointer"
            title="Git & GitHub Remote Manager"
          >
            <Github className="w-4 h-4 text-indigo-400" />
            <span className="hidden sm:inline">GitHub Sync</span>
          </button>
        )}

        {/* Launch Task Button */}
        <button
          onClick={onOpenNewTask}
          id="btn-new-task"
          className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-sm font-semibold shadow-lg shadow-blue-600/25 transition-all duration-200 active:scale-95 border border-blue-400/30 cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          <span>Launch Autonomous Run</span>
        </button>
      </div>
    </header>
  );
}
