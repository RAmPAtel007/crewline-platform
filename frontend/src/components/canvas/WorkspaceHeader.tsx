"use client";

import React from "react";
import Link from "next/link";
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
  PanelLeft,
  LogOut,
  User,
} from "lucide-react";

interface WorkspaceHeaderProps {
  activeRepo: string;
  sessionId: string;
  turnCount: number;
  activeStatus?: string;
  totalRuns: number;
  projectName?: string;
  isSidebarOpen?: boolean;
  user?: { name: string; email: string; avatarUrl?: string } | null;
  onLogout?: () => void;
  onToggleSidebar?: () => void;
  onOpenNewProject?: () => void;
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
  projectName,
  isSidebarOpen,
  user,
  onLogout,
  onToggleSidebar,
  onOpenNewProject,
  onOpenHistory,
  onNewSession,
  onOpenCodebaseExplorer,
  onStop,
}: WorkspaceHeaderProps) {
  return (
    <header className="fixed top-0 left-0 right-0 z-30 bg-white/95 backdrop-blur-md border-b border-slate-200/90 px-4 sm:px-6 py-2.5 shadow-xs">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-3 sm:gap-4">
        {/* Left: Sidebar Toggle + Brand + Active Workspace Repo */}
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          {onToggleSidebar && (
            <button
              onClick={onToggleSidebar}
              title="Toggle Projects Sidebar"
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 border border-slate-200/70 transition-colors cursor-pointer shrink-0"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
          )}

          <Link href="/" className="flex items-center gap-2 shrink-0 group" title="Return to Landing Page">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-sm shadow-blue-500/20 group-hover:scale-105 transition-transform">
              <Sparkles className="w-4 h-4" />
            </div>
            <span className="font-bold text-slate-900 text-sm tracking-tight hidden sm:inline">
              Crewline
            </span>
          </Link>

          <div className="h-4 w-px bg-slate-200 shrink-0 hidden sm:block" />

          {/* Active Workspace Pill (Click to open Codebase Explorer) */}
          <div className="flex items-center gap-2 min-w-0">
            {projectName && (
              <span className="font-bold text-slate-800 text-xs truncate max-w-[120px] sm:max-w-[180px] hidden md:inline">
                {projectName}
              </span>
            )}

            <button
              onClick={onOpenCodebaseExplorer}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 border border-slate-200 text-slate-800 text-xs font-semibold shrink-0 transition-colors cursor-pointer"
              title="Click to open Codebase Explorer"
            >
              <FolderCode className="w-3.5 h-3.5 text-blue-600" />
              <span className="truncate max-w-[160px] sm:max-w-xs">{activeRepo}</span>
            </button>

            <span
              suppressHydrationWarning
              className="hidden lg:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-50 border border-slate-200/80 text-slate-500 text-[11px] font-mono shrink-0"
            >
              Session #{sessionId ? sessionId.replace("sess-", "").slice(0, 6) : "......"} • Turn {turnCount}
            </span>
          </div>
        </div>

        {/* Middle / Right: Live Status Badge + Controls */}
        <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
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

          {/* New Project Quick Button */}
          {onOpenNewProject && (
            <button
              onClick={onOpenNewProject}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 text-xs font-semibold transition-colors cursor-pointer"
              title="Create a new project workspace"
            >
              <Plus className="w-3.5 h-3.5 text-blue-600" />
              <span className="hidden sm:inline">New Project</span>
            </button>
          )}

          {/* New Workspace Session */}
          <button
            onClick={onNewSession}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 hover:border-slate-300 text-slate-700 text-xs font-medium transition-colors cursor-pointer"
            title="Start fresh session in current project"
          >
            <Plus className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden sm:inline">New Turn</span>
          </button>

          {/* User Profile or Sign In Link */}
          {user ? (
            <div className="flex items-center gap-1.5 pl-1.5 border-l border-slate-200">
              <div
                className="w-7 h-7 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-600 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs"
                title={user.email}
              >
                {user.avatarUrl ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={user.avatarUrl}
                    alt={user.name}
                    className="w-full h-full rounded-lg object-cover"
                  />
                ) : (
                  user.name.charAt(0).toUpperCase()
                )}
              </div>
              <span className="text-xs font-semibold text-slate-700 hidden lg:inline max-w-[100px] truncate">
                {user.name.split(" ")[0]}
              </span>
              {onLogout && (
                <button
                  onClick={onLogout}
                  title="Sign out of Crewline"
                  className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ) : (
            <Link
              href="/login"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-xs transition-colors"
            >
              <User className="w-3.5 h-3.5" />
              <span>Sign In</span>
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
