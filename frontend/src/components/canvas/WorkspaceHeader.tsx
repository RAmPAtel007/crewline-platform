"use client";

import React from "react";
import {
  Sparkles,
  FolderCode,
  History,
  RotateCcw,
  CheckCircle2,
  Clock,
  XCircle,
  Plus,
  PlayCircle,
  Layers,
  FolderTree,
  Square,
} from "lucide-react";

interface WorkspaceHeaderProps {
  activeRepo: string;
  sessionId: string;
  turnCount: number;
  activeStatus?: string;
  totalRuns: number;
  onOpenHistory: () => void;
  onNewSession: () => void;
  onOpenCodebaseExplorer: () => void;
  onStop?: () => void;
}

export function WorkspaceHeader({
  activeRepo,
  sessionId,
  turnCount,
  activeStatus,
  totalRuns,
  onOpenHistory,
  onNewSession,
  onOpenCodebaseExplorer,
  onStop,
}: WorkspaceHeaderProps) {
  return (
    <header className="fixed top-0 left-0 right-0 z-30 bg-white/95 backdrop-blur-md border-b border-slate-200/90 px-6 py-2.5 shadow-xs">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
        {/* Left: Brand + Active Workspace Repo */}
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-sm shadow-blue-500/20">
              <Sparkles className="w-4 h-4" />
            </div>
            <span className="font-bold text-slate-900 text-sm tracking-tight hidden sm:inline">
              Crewline
            </span>
          </div>

          <div className="h-4 w-px bg-slate-200 shrink-0 hidden sm:block" />

          {/* Active Workspace Pill (Click to open Codebase Explorer) */}
          <div className="flex items-center gap-2 min-w-0">
            <button
              onClick={onOpenCodebaseExplorer}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 border border-slate-200 text-slate-800 text-xs font-semibold shrink-0 transition-colors cursor-pointer"
              title="Click to open Codebase Explorer"
            >
              <FolderCode className="w-3.5 h-3.5 text-blue-600" />
              <span className="truncate max-w-[200px] sm:max-w-xs">{activeRepo}</span>
            </button>

            <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-50 border border-slate-200/80 text-slate-500 text-[11px] font-mono shrink-0">
              Session #{sessionId.replace("sess-", "").slice(0, 6)} • Turn {turnCount}
            </span>
          </div>
        </div>

        {/* Middle / Right: Live Status Badge + Controls */}
        <div className="flex items-center gap-2.5 shrink-0">
          {/* Status Badge */}
          {activeStatus === "RUNNING" && (
            <div className="flex items-center gap-1.5">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-700 text-xs font-semibold">
                <span className="w-2 h-2 rounded-full bg-blue-600 animate-pulse" />
                Running Turn {turnCount}
              </span>
              {onStop && (
                <button
                  onClick={onStop}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-50 hover:bg-rose-100 border border-rose-200 text-rose-700 text-xs font-semibold transition-colors cursor-pointer"
                  title="Stop running execution"
                >
                  <Square className="w-3 h-3 fill-current" />
                  Stop
                </button>
              )}
            </div>
          )}
          {activeStatus === "CANCELLED" && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-700 text-xs font-semibold">
              <Square className="w-3.5 h-3.5" />
              Turn Cancelled
            </span>
          )}
          {activeStatus === "WAITING_APPROVAL" && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-300 text-amber-700 text-xs font-bold animate-pulse">
              <Clock className="w-3.5 h-3.5" />
              Action Required
            </span>
          )}
          {activeStatus === "SUCCESS" && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
              <CheckCircle2 className="w-3.5 h-3.5" />
              Turn Verified
            </span>
          )}
          {activeStatus === "FAILED" && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-xs font-semibold">
              <XCircle className="w-3.5 h-3.5" />
              Turn Failed
            </span>
          )}
          {!activeStatus && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              Ready
            </span>
          )}

          {/* Codebase Explorer Button */}
          <button
            onClick={onOpenCodebaseExplorer}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium border border-slate-200/80 transition-colors cursor-pointer"
            title="Explore Repository Files, AST Symbols & Search"
          >
            <FolderTree className="w-3.5 h-3.5 text-blue-600" />
            <span className="hidden sm:inline">Codebase</span>
          </button>

          {/* Runs History Button */}
          <button
            onClick={onOpenHistory}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium border border-slate-200/80 transition-colors cursor-pointer"
            title="View Turn History"
          >
            <History className="w-3.5 h-3.5 text-slate-500" />
            <span className="hidden sm:inline">Turns</span>
            <span className="px-1.5 py-0.2 rounded-full bg-slate-200 text-[10px] font-bold">
              {totalRuns}
            </span>
          </button>

          {/* New Workspace Session */}
          <button
            onClick={onNewSession}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 hover:border-slate-300 text-slate-700 text-xs font-medium transition-colors cursor-pointer"
            title="Start fresh session on a different repository"
          >
            <Plus className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden sm:inline">New Session</span>
          </button>
        </div>
      </div>
    </header>
  );
}
